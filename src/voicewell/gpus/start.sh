#!/usr/bin/env bash
set -euo pipefail
exec 3>&1
export STEPS_DESCRIPTOR=3
reached() { echo "Reached $1 at $(date -u +%FT%TZ)." >&3; }
reached running
cd "$(mktemp -d)"

fetch_and_install() {
  local uv_version=0.13.10 torch_index
  curl -fsS --max-time 300 --retry 5 --retry-all-errors -H @- "$CODE_ADDRESS" <<< "${CODE_HEADERS-}" | tar xz
  echo "Fetched the code in $SECONDS s."
  curl -LsSf "https://astral.sh/uv/$uv_version/install.sh" | sh > /dev/null
  export PATH="$HOME/.local/bin:$PATH"
  uv export --locked --quiet --no-default-groups --group torch-cuda "$@" --no-hashes --no-emit-project -o requirements.txt
  torch_index=$(python3 -c '
import tomllib
uv = tomllib.load(open("pyproject.toml", "rb"))["tool"]["uv"]
(cuda,) = (source["index"] for source in uv["sources"]["torch"] if source["group"] == "torch-cuda")
(url,) = (index["url"] for index in uv["index"] if index["name"] == cuda)
print(url)')
  uv pip install --system --break-system-packages --python "$(command -v python3)" --index-strategy unsafe-best-match \
    --extra-index-url "$torch_index" --no-deps -r requirements.txt
  export PYTHONPATH=src PYTHONUNBUFFERED=1
  reached installed
}
