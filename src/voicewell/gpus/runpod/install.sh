#!/usr/bin/env bash
set -euo pipefail
uv_version=0.13.10
curl -LsSf "https://astral.sh/uv/$uv_version/install.sh" | sh > /dev/null
export PATH="$HOME/.local/bin:$PATH"
uv export --locked --quiet --no-default-groups --group torch-cuda "$@" --no-hashes --no-emit-project -o requirements.txt
uv pip install --system --break-system-packages --python "$(command -v python3)" --index-strategy unsafe-best-match \
  --extra-index-url https://download.pytorch.org/whl/cu128 --no-deps -r requirements.txt
