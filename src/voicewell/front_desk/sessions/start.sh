#!/usr/bin/env bash
trap '[[ $? == 0 ]] || sleep "$STAYS_SECONDS_AFTER_FAILING"' EXIT
fetch_and_install --group session
cloudflared_version=2026.12.0
curl -fsSL --retry 5 -o /usr/local/bin/cloudflared \
  "https://github.com/cloudflare/cloudflared/releases/download/$cloudflared_version/cloudflared-linux-amd64"
chmod +x /usr/local/bin/cloudflared
echo "Opening the tunnel and starting the session, after $SECONDS s."
cloudflared tunnel --no-autoupdate run &
HF_HUB_DISABLE_PROGRESS_BARS=1 python3 -P src/voicewell/session/listener/model_files.py &
python3 -c 'from voicewell.session.main import main; main()'
