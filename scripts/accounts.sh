# What scripts/check-accounts and scripts/set-up-accounts both need to know of the outside accounts, sourced by both;
# scripts/bench sources it too, for `key`.
# shellcheck shell=bash

DOMAIN=voicewell.stream
# The one fixed Session address: the tunnel sends it to the Session app, on port 8080 of the session's GPU.
# shellcheck disable=SC2034 # read by the scripts that source this
SESSION_HOST=session.$DOMAIN
# shellcheck disable=SC2034 # read by the scripts that source this
SESSION_APP_URL=http://localhost:8080
ACCOUNTS_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)

# key NAME prints the key saved in the Mac's Keychain as NAME, and fails if there is none.
key() { security find-generic-password -s "$1" -w 2>/dev/null; }

# Cloudflare's id for the domain, as the saved Cloudflare token sees it; empty if the token can't see the domain.
cloudflare_zone() {
  cloudflare "zones?name=$DOMAIN" \
    | python3 -c 'import json,sys; r=json.load(sys.stdin).get("result") or [{}]; print(r[0].get("id",""))' 2>/dev/null
}

# The one table of the settings handed over from the Mac's Keychain: each setting's name, then, after its colon, the
# Keychain key it is saved as. scripts/bench hands over every one; scripts/set-up-accounts stages RunPod's on Fly.
KEYCHAIN_SETTINGS=(TIGRIS_HOME_BUCKET:tigris-home-bucket TIGRIS_HOME_KEY_ID:tigris-home-key-id
  TIGRIS_HOME_SECRET:tigris-home-secret RUNPOD_API_KEY:runpod-api-key HUGGINGFACE_TOKEN:huggingface-token
  ANTHROPIC_API_KEY:anthropic-api-key)

# The RunPod secrets a session's GPU reads, so no key travels in a rental: each Front desk setting naming one, then the
# secret's name, its Keychain key's with - as _, the only names RunPod fills in (docs.runpod.io/pods/templates/secrets).
# shellcheck disable=SC2034 # read by the scripts that source this
RUNPOD_SECRETS=(ANTHROPIC_KEY_RUNPOD_SECRET:anthropic_api_key SESSION_KEY_ID_RUNPOD_SECRET:tigris_session_key_id
  SESSION_KEY_SECRET_RUNPOD_SECRET:tigris_session_secret TUNNEL_TOKEN_RUNPOD_SECRET:voicewell_tunnel_token)

# runpod_secret_key NAME prints the Keychain key the RunPod secret NAME holds.
runpod_secret_key() { key "${1//_/-}"; }

# runpod_secret_about NAME prints the description the RunPod secret NAME is given: a short one-way fingerprint of the
# Keychain key it holds, as a RunPod secret can't be read back.
runpod_secret_about() {
  printf "Voicewell: the Keychain's %s, fingerprint %s" "${1//_/-}" \
    "$(printf '%s' "$(runpod_secret_key "$1")" | shasum -a 256 | cut -c1-12)"
}

# runpod_secret_current NAME HELD tells whether HELD, as runpod_secrets_held prints it, has the RunPod secret NAME
# holding its Keychain key.
runpod_secret_current() {
  [[ -n "$(runpod_secret_key "$1")" ]] && awk -F'\t' -v n="$1" -v about="$(runpod_secret_about "$1")" '$2 == n && $3 == about {f=1} END {exit !f}' <<< "$2"
}

# runpod_graphql BODY sends RunPod's GraphQL API the request BODY, a JSON object, and prints its answer.
runpod_graphql() {
  curl -s --max-time 15 -H @- -H 'content-type: application/json' https://api.runpod.io/graphql --data @<(printf '%s' "$1") \
    <<< "authorization: Bearer $(key runpod-api-key)"
}

# The RunPod secrets the account holds, one per line: its id, name and description, separated by tabs.
runpod_secrets_held() {
  runpod_graphql '{"query":"{ myself { secrets { id name description } } }"}' \
    | jq -r '.data.myself.secrets[]? | [.id, .name, .description // ""] | @tsv' 2>/dev/null
}

# The Cloudflare account and the tunnel the saved tunnel token belongs to, separated by a space.
tunnel_ids() {
  # A tunnel token is base64 JSON naming its account (a) and tunnel (t).
  key voicewell-tunnel-token | base64 -d 2>/dev/null \
    | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["a"], d["t"])' 2>/dev/null
}

# cloudflare PATH [CURL ARGS...] asks Cloudflare's API for PATH with the saved token, and prints its answer.
cloudflare() {
  local path=$1; shift
  curl -s --max-time 15 -H @- "$@" "https://api.cloudflare.com/client/v4/$path" <<< "authorization: Bearer $(key cloudflare-api-token)"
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

# without_api_billing COMMAND... runs COMMAND without the variables that make Claude Code bill the API instead of the
# Claude subscription: every ANTHROPIC_ and CLAUDE_CODE_USE_ one, the same the Benchmark's ClaudeCode strips.
without_api_billing() {
  local name unset=()
  for name in $(compgen -e); do
    if [[ $name == ANTHROPIC_* || $name == CLAUDE_CODE_USE_* ]]; then unset+=(-u "$name"); fi
  done
  env ${unset[@]+"${unset[@]}"} "$@"
}

# The Front desk's app on Fly, named once in fly.toml.
front_desk_app() { sed -n 's/^app = "\(.*\)"$/\1/p' "$ACCOUNTS_REPO/fly.toml"; }

# The names of the settings the Front desk's app holds on Fly, staged or live, one per line.
front_desk_settings_held() {
  fly secrets list -a "$(front_desk_app)" --json 2>/dev/null \
    | python3 -c 'import json,sys; [print(s["name"]) for s in json.load(sys.stdin)]' 2>/dev/null
}

# Whether the domain reaches this build's Front desk, which alone answers the deploy gate's ask.
domain_reaches_front_desk() { (cd "$ACCOUNTS_REPO" && uv run --locked deploy-gate "https://$DOMAIN" >/dev/null 2>&1); }
