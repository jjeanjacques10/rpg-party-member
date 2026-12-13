#!/usr/bin/env bash
# Instala dependencias, baixa os modelos e compila a interface (macOS/Linux).
set -euo pipefail
cd "$(dirname "$0")/.."

command -v uv >/dev/null || { echo "Instale o uv: https://docs.astral.sh/uv/"; exit 1; }
command -v npm >/dev/null || { echo "Instale o Node.js 22 ou mais novo"; exit 1; }

extras=()
if command -v nvidia-smi >/dev/null; then extras=(--extra cuda); fi
uv sync ${extras[@]+"${extras[@]}"}
uv run python scripts/download_models.py "$@"
(cd frontend && npm ci && npm run build)
[ -f .env ] || cp .env.example .env
echo "Pronto. Edite o .env e rode: scripts/run.sh"
