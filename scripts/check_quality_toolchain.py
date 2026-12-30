"""Prevent independent quality-tool updates from changing CI formatting."""

import argparse
import json
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def locked_version(root: Path, name: str) -> str:
    packages = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))["package"]
    return next(package["version"] for package in packages if package["name"] == name)


def check_toolchain(root: Path) -> list[str]:
    ruff = locked_version(root, "ruff")
    prek = locked_version(root, "prek")
    package = json.loads((root / "package.json").read_text(encoding="utf-8"))
    biome = package["devDependencies"]["@biomejs/biome"]
    lock = json.loads((root / "package-lock.json").read_text(encoding="utf-8"))
    mise = tomllib.loads((root / "mise.toml").read_text(encoding="utf-8"))["tools"]
    hooks = (root / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    schema = json.loads((root / "biome.json").read_text(encoding="utf-8"))["$schema"]
    checks = {
        "mise Ruff": mise["ruff"] == ruff,
        "mise prek": mise["prek"] == prek,
        "Ruff hook": bool(re.search(rf"repo: https://github.com/astral-sh/ruff-pre-commit\n    rev: v{re.escape(ruff)}\n", hooks)),
        "Biome package lock": lock["packages"]["node_modules/@biomejs/biome"]["version"] == biome,
        "Biome hook": bool(re.search(rf'repo: https://github.com/biomejs/pre-commit\n    rev: "v{re.escape(biome)}"\n', hooks)),
        "Biome schema": schema == f"https://biomejs.dev/schemas/{biome}/schema.json",
        "Ruff safe-fix order": hooks.index("- id: ruff-check") < hooks.index("- id: ruff-format"),
    }
    return [name for name, valid in checks.items() if not valid]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prek-version", action="store_true")
    parser.add_argument("--installed-prek")
    args = parser.parse_args()
    if args.prek_version:
        print(locked_version(ROOT, "prek"))
        return
    # prek >= 0.6 appends "(<commit> <date>)" to its version line: compare name and version only.
    if args.installed_prek is not None and args.installed_prek.split()[:2] != ["prek", locked_version(ROOT, "prek")]:
        raise SystemExit("Install prek from the frozen uv.lock before running the gate.")
    if errors := check_toolchain(ROOT):
        raise SystemExit("Quality toolchain drift: " + ", ".join(errors))


if __name__ == "__main__":
    main()
