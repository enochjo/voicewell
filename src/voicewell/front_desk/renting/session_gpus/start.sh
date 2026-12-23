#!/usr/bin/env bash
# What a session's GPU runs as it boots: it fetches the code from the Front desk, installs it, opens the tunnel and runs
# the session, and RunPod deletes the GPU once the session exits or any step fails. Its retry counts are guessed.
set -euo pipefail
# A failed start stays up long enough for the Front desk, which looks each minute, to keep its log before RunPod deletes
# both. Guessed: a minute, and the while a look takes.
trap '[[ $? == 0 ]] || sleep 90' EXIT
cd "$(mktemp -d)"
# The Shared secret goes as a Front desk ask carries it, read from input so it stays out of the process list.
curl -fsS --retry 5 --retry-all-errors -H @- "$CODE_ADDRESS" <<< "Authorization: Bearer $SHARED_SECRET" | tar xz
echo "Fetched the code in $SECONDS s."
bash src/voicewell/front_desk/renting/install_on_a_gpu.sh --group session --group torch-cuda
cloudflared_version=2026.12.0 # pinned, so a new release can't change how Phones reach the session
curl -fsSL --retry 5 -o /usr/local/bin/cloudflared \
  "https://github.com/cloudflare/cloudflared/releases/download/$cloudflared_version/cloudflared-linux-amd64"
chmod +x /usr/local/bin/cloudflared
echo "Installed in $SECONDS s; opening the tunnel and starting the session."
# The tunnel reads its token from TUNNEL_TOKEN, this session's own, and sends its Session address to port 8080.
cloudflared tunnel --no-autoupdate run &
PYTHONUNBUFFERED=1 PYTHONPATH=src python3 -c 'from voicewell.startups.session_gpu import main; main()'
