#!/usr/bin/env bash
# A remake's work on a GPU the Bench rented, running RunPod's template (ADR 130). Run from the folder holding the code
# the Bench sent from the Mac, laid out as in the checkout, and the remake's order, with the Home shelf's keys and
# HF_TOKEN set. It installs the session's and the Bench's libraries from the lock file into the template's own Python,
# keeping the template's PyTorch, then hears each Test clip the order names and keeps its Recorded hearing on the
# Home shelf. It prints what it did and exits 1 at the first failure.
set -euo pipefail

UV_VERSION=0.13.10
curl -LsSf "https://astral.sh/uv/$UV_VERSION/install.sh" | sh > /dev/null
export PATH="$HOME/.local/bin:$PATH"
# The Bench's command module reaches every adapter, so the Front desk's group comes too; it has no models.
# torch-cuda is PyTorch's CUDA build, matching the template's (pyproject.toml).
uv export --locked --quiet --no-default-groups --group session --group torch-cuda --group bench --group front-desk \
  --no-hashes --no-emit-project -o requirements.txt
uv pip install --system --break-system-packages --python "$(command -v python3)" --index-strategy unsafe-best-match \
  --extra-index-url https://download.pytorch.org/whl/cu128 -r requirements.txt
echo "Installed in $SECONDS s; hearing the Test clips."
PYTHONPATH=src python3 -c 'from voicewell.bench.commands import hear_on_this_gpu_main; hear_on_this_gpu_main()'
echo "Every Test clip asked for is heard and kept on the Home shelf, in $SECONDS s in all."
