# What scripts/check-accounts and scripts/set-up-accounts both need to know of the outside accounts, sourced by both;
# scripts/bench sources it too, for `key`.
# shellcheck shell=bash

DOMAIN=voicewell.stream
ACCOUNTS_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)

# key NAME prints the key saved in the Mac's Keychain as NAME, and fails if there is none.
key() { security find-generic-password -s "$1" -w 2>/dev/null; }

# Cloudflare's id for the domain, as the saved Cloudflare token sees it; empty if the token can't see the domain.
cloudflare_zone() {
  curl -s --max-time 15 -H @- "https://api.cloudflare.com/client/v4/zones?name=$DOMAIN" \
      <<< "authorization: Bearer $(key cloudflare-api-token)" \
    | python3 -c 'import json,sys; r=json.load(sys.stdin).get("result") or [{}]; print(r[0].get("id",""))' 2>/dev/null
}

# The one table of the settings handed over from the Mac's Keychain: each setting's name, then, after its colon, the
# Keychain key it is saved as. scripts/bench hands over every one; scripts/set-up-accounts stages RunPod's on Fly.
KEYCHAIN_SETTINGS=(TIGRIS_HOME_BUCKET:tigris-home-bucket TIGRIS_HOME_KEY_ID:tigris-home-key-id
  TIGRIS_HOME_SECRET:tigris-home-secret RUNPOD_API_KEY:runpod-api-key HUGGINGFACE_TOKEN:huggingface-token
  ANTHROPIC_API_KEY:anthropic-api-key RUNPOD_NOTIFY_EMAIL:runpod-notify-email)

# The email address of the RunPod account the saved key belongs to; empty if RunPod refuses the key.
# Calls RunPod directly, not through the app: the account check runs before the app's code is installed.
runpod_account_email() {
  curl -s --max-time 15 -H @- https://api.runpod.io/v2/account <<< "authorization: Bearer $(key runpod-api-key)" \
    | python3 -c 'import json,sys; print(json.load(sys.stdin).get("email",""))' 2>/dev/null
}

# setting NAME prints the setting named NAME as the Keychain holds it, and fails if KEYCHAIN_SETTINGS lacks it or the
# Keychain has no key for it.
setting() {
  local pair
  for pair in "${KEYCHAIN_SETTINGS[@]}"; do
    if [[ ${pair%%:*} == "$1" ]]; then key "${pair#*:}"; return; fi
  done
  return 1
}

# The Front desk's app on Fly, named once in fly.toml.
front_desk_app() { sed -n 's/^app = "\(.*\)"$/\1/p' "$ACCOUNTS_REPO/fly.toml"; }

# The names of the settings the Front desk's app holds on Fly, staged or live, one per line.
front_desk_settings_held() {
  fly secrets list -a "$(front_desk_app)" --json 2>/dev/null \
    | python3 -c 'import json,sys; [print(s["name"]) for s in json.load(sys.stdin)]' 2>/dev/null
}

# Whether the domain reaches this build's Front desk, which alone answers the deploy gate's ask (ADR 110).
domain_reaches_front_desk() { (cd "$ACCOUNTS_REPO" && uv run --locked deploy-gate "https://$DOMAIN" >/dev/null 2>&1); }
