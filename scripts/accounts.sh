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

# The GitHub secrets the Install trial's workflow reads (.github/workflows/install-trial.yml), each saved from the
# Keychain key named after its colon: the RunPod and Hugging Face keys, and the Home shelf's bucket and Tigris key.
INSTALL_TRIAL_KEYS=(RUNPOD_API_KEY:runpod-api-key HUGGINGFACE_TOKEN:huggingface-token
  TIGRIS_HOME_BUCKET:tigris-home-bucket TIGRIS_HOME_KEY_ID:tigris-home-key-id TIGRIS_HOME_SECRET:tigris-home-secret)

# The names of the GitHub secrets the Install trial's workflow lacks, one per line; all of them when GitHub can't be read.
install_trial_secrets_missing() {
  local held
  held=$(gh secret list --json name --jq '.[].name' 2>/dev/null)
  comm -23 <(printf '%s\n' "${INSTALL_TRIAL_KEYS[@]%%:*}" | sort) <(sort <<< "$held")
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
