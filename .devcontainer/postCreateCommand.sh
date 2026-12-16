#!/bin/bash
# Same setup as `mise run init`: locked dependencies, then the canonical Git hooks.
set -euxo pipefail
uv sync --frozen
uv run --no-sync prek install --force --prepare-hooks --hook-type pre-commit --hook-type commit-msg
uv run --no-sync prek install --force --config .pre-commit-pre-push.yaml --prepare-hooks --hook-type pre-push
echo "Done!"
