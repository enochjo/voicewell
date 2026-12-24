#!/usr/bin/env bash
# Installs the code unpacked in the working folder into a rented GPU's own Python, which already holds RunPod's PyTorch,
# with the libraries of the groups its arguments name, each as --group NAME, as the lock file pins them.
set -euo pipefail
uv_version=0.13.10 # pinned, so a new uv release can't change how a GPU installs
curl -LsSf "https://astral.sh/uv/$uv_version/install.sh" | sh > /dev/null
export PATH="$HOME/.local/bin:$PATH"
# torch-cuda, always: without it the GPU would silently run the template's own PyTorch. --no-deps: the export already
# pins every library, and resolving again would ask chime-utils for tools the lock file leaves out.
uv export --locked --quiet --no-default-groups --group torch-cuda "$@" --no-hashes --no-emit-project -o requirements.txt
uv pip install --system --break-system-packages --python "$(command -v python3)" --index-strategy unsafe-best-match \
  --extra-index-url https://download.pytorch.org/whl/cu128 --no-deps -r requirements.txt
