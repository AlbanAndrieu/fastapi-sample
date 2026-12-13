"""Garde des routes de démonstration réservées à ENV=dev."""

import os

from fastapi import HTTPException, status


def dev_only_enabled() -> bool:
    return os.environ.get("ENV") == "dev"


def require_dev_env() -> None:
    # Hors dev, ces routes de démo (login, register, erreurs volontaires) élargissent
    # la surface scannée par ZAP sans valeur métier : 404 comme si elles n'existaient pas.
    if not dev_only_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
