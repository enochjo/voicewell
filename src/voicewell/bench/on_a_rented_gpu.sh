#!/usr/bin/env bash
# A remake's work on a GPU the Bench rented (ADR 130), run by on_a_rented_gpu_at_boot.sh from the folder holding the
# code the Mac sent. Exits 1 at the first failure.
set -euo pipefail

UV_VERSION=0.13.10
curl -LsSf "https://astral.sh/uv/$UV_VERSION/install.sh" | sh > /dev/null
export PATH="$HOME/.local/bin:$PATH"
# The Bench's command module reaches every adapter, so the Front desk's group comes too. --no-deps: the export already
# pins every library, and resolving again would ask chime-utils for tools the lock file leaves out.
uv export --locked --quiet --no-default-groups --group session --group torch-cuda --group bench --group front-desk \
  --no-hashes --no-emit-project -o requirements.txt
uv pip install --system --break-system-packages --python "$(command -v python3)" --index-strategy unsafe-best-match \
  --extra-index-url https://download.pytorch.org/whl/cu128 --no-deps -r requirements.txt
echo "Installed in $SECONDS s; hearing the Test clips."
PYTHONPATH=src python3 -c 'from voicewell.bench.commands import hear_on_this_gpu_main; hear_on_this_gpu_main()'
echo "Every Test clip asked for is heard and kept on the Home shelf, in $SECONDS s in all."
