#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# --no-sync preserva os extras instalados pelo setup (cuda, piper, denoise).
exec uv run --no-sync party-member serve "$@"
