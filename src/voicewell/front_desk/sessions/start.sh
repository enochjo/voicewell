#!/usr/bin/env bash
set -euo pipefail
trap '[[ $? == 0 ]] || sleep "$STAYS_SECONDS_AFTER_FAILING"' EXIT
cd "$(mktemp -d)"
curl -fsS --retry 5 --retry-all-errors -H @- "$CODE_ADDRESS" <<< "$CODE_HEADER" | tar xz
echo "Fetched the code in $SECONDS s."
bash src/voicewell/gpus/runpod/install.sh --group session
cloudflared_version=2026.12.0
curl -fsSL --retry 5 -o /usr/local/bin/cloudflared \
  "https://github.com/cloudflare/cloudflared/releases/download/$cloudflared_version/cloudflared-linux-amd64"
chmod +x /usr/local/bin/cloudflared
echo "Installed in $SECONDS s; opening the tunnel and starting the session."
cloudflared tunnel --no-autoupdate run &
PYTHONUNBUFFERED=1 PYTHONPATH=src python3 -c 'from voicewell.session.main import main; main()'
