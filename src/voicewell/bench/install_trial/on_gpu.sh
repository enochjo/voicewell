#!/usr/bin/env bash
# The install trial's part on a rented GPU running RunPod's template (ADR 130). Run from a folder holding
# the app's code laid out as in the checkout, and load_models.py, with HF_TOKEN set. It installs the GPU's group from
# the lock file both ways ADR 130 weighs, timing each, and loads the GPU listener's three models with each. It prints its report as it goes and
# exits 1 if any step failed, after trying every step.
set -uo pipefail

UV_VERSION=0.13.10
failed=0
heading() { printf '\n== %s\n' "$1"; }
# timed NAME COMMAND...: runs the command, then prints how long it took and whether it failed.
timed() {
  local name="$1" began=$SECONDS; shift
  if "$@"; then printf -- '-- %s: took %s s\n' "$name" "$((SECONDS - began))"
  else printf -- '-- %s: FAILED after %s s\n' "$name" "$((SECONDS - began))"; failed=1; fi
}
# What uv put in or took out of an environment, of PyTorch and the CUDA libraries it brings.
changed_pytorch() { grep -E '^ [-+~] (torch|torchaudio|nvidia-)' "$1" || echo "   (none: every one already matched the lock file)"; }

heading "The GPU and what RunPod's template carries"
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader
echo "template python: $(command -v python3) $(python3 --version 2>&1)"
python3 -c 'import torch, torchaudio; print("template torch", torch.__version__, "torchaudio", torchaudio.__version__, "CUDA", torch.version.cuda)' \
  || echo "template torch: none"
echo "lock file pins: $(grep -A1 -E '^name = "(torch|torchaudio)"$' uv.lock | grep -oE 'version = "[^"]*cu[^"]*"' | tr '\n' ' ')"

heading "Installing uv $UV_VERSION"
timed "installing uv" bash -c "curl -LsSf https://astral.sh/uv/$UV_VERSION/install.sh | sh > /dev/null"
export PATH="$HOME/.local/bin:$PATH"
# The GPU's group, and torch-cuda: PyTorch's CUDA build, matching the template's (pyproject.toml).
uv export --locked --quiet --no-default-groups --group session --group torch-cuda --no-hashes --no-emit-project \
  -o requirements.txt

heading "Way 1: the lock file's libraries installed into the template's own Python, keeping what already matches"
# Its own download cache, so neither way is sped up by the other's downloads.
timed "way 1 install" env UV_CACHE_DIR=/tmp/uv-way-1 uv pip install --system --break-system-packages \
  --python "$(command -v python3)" --index-strategy unsafe-best-match \
  --extra-index-url https://download.pytorch.org/whl/cu128 -r requirements.txt 2> way-1.log
tail -n 3 way-1.log
echo "PyTorch and CUDA libraries way 1 replaced:"; changed_pytorch way-1.log

heading "Way 2: every library installed from the lock file into a fresh environment, as at every start"
timed "way 2 install" env UV_CACHE_DIR=/tmp/uv-way-2 UV_PROJECT_ENVIRONMENT=/tmp/way-2 \
  uv sync --locked --no-default-groups --group session --group torch-cuda --no-install-project 2> way-2.log
tail -n 3 way-2.log
echo "PyTorch and CUDA libraries way 2 installed:"; changed_pytorch way-2.log

heading "Loading the three models with way 1's Python (downloads them first)"
timed "way 1 download and load" env PYTHONPATH=src python3 load_models.py

heading "Loading the three models with way 2's Python (already downloaded)"
timed "way 2 load" env PYTHONPATH=src /tmp/way-2/bin/python load_models.py

heading "Done in $SECONDS s on the GPU"
exit "$failed"
