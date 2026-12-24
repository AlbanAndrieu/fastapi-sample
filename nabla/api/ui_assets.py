"""UI assets, addressed by their content so a browser never mixes two releases.

FastAPI Cloud replaces our ``no-store`` with ``public, max-age=14400`` on ``.js``
and ``.css``. The modules import each other by relative path without a version, so
a visitor could run a new page with modules cached before the deployment. Placing
the content hash in the directory versions every relative import at once.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, Response

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
ASSETS_PATH = "/api/assets"


def assets_revision(directory: Path) -> str:
    """Digest of every asset name and content, identical on all replicas of a build."""
    digest = hashlib.sha256()
    for path in sorted(item for item in directory.rglob("*") if item.is_file()):
        content = path.read_bytes()
        digest.update(f"{path.relative_to(directory).as_posix()}\0{len(content)}\0".encode())
        digest.update(content)
    return digest.hexdigest()[:16]


ASSETS_REVISION = assets_revision(ASSETS_DIR)
VERSIONED_PATH = f"{ASSETS_PATH}/r-{ASSETS_REVISION}"


def asset_url(name: str) -> str:
    return f"{VERSIONED_PATH}/{name}"


def _no_store(response: Response) -> None:
    """The unversioned address must reflect the currently deployed release."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"


def _immutable(response: Response) -> None:
    """This address can only ever serve this content."""
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"


def register_ui_assets(app: FastAPI) -> None:
    """Serve UI assets as FastAPI frontends: routes win, no SPA fallback."""
    for path, policy in ((VERSIONED_PATH, _immutable), (ASSETS_PATH, _no_store)):
        assets = APIRouter(dependencies=[Depends(policy)])
        assets.frontend(path, directory=ASSETS_DIR, fallback=None)
        app.include_router(assets)
