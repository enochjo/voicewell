# What scripts/check-accounts and scripts/set-up-accounts both need to know of the outside accounts, sourced by both;
# scripts/bench sources it too, for `key`.
# shellcheck shell=bash

DOMAIN=voicewell.stream
ACCOUNTS_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)

# key NAME prints the key saved in the Mac's Keychain as NAME, and fails if there is none.
key() { security find-generic-password -s "$1" -w 2>/dev/null; }

# Cloudflare's id for the domain, as the saved Cloudflare token sees it; empty if the token can't see the domain.
cloudflare_zone() {
  cloudflare "zones?name=$DOMAIN" \
    | python3 -c 'import json,sys; r=json.load(sys.stdin).get("result") or [{}]; print(r[0].get("id",""))' 2>/dev/null
}

# Cloudflare's id for the account that holds the domain, where each session's tunnel is made; empty if the token can't
# see the domain.
cloudflare_account() { cloudflare "zones?name=$DOMAIN" | jq -r '.result[0].account.id // empty' 2>/dev/null; }

# The one table of the settings handed over from the Mac's Keychain: each setting's name, then, after its colon, the
# Keychain key it is saved as. scripts/bench hands over every one; scripts/set-up-accounts stages RunPod's on Fly.
KEYCHAIN_SETTINGS=(TIGRIS_HOME_BUCKET:tigris-home-bucket TIGRIS_HOME_KEY_ID:tigris-home-key-id
  TIGRIS_HOME_SECRET:tigris-home-secret RUNPOD_API_KEY:runpod-api-key HUGGINGFACE_TOKEN:huggingface-token
  ANTHROPIC_API_KEY:anthropic-api-key)

# The RunPod secrets a session's GPU reads, so no key travels in a rental: each Front desk setting naming one, then the
# secret's name, its Keychain key's with - as _, the only names RunPod fills in (docs.runpod.io/pods/templates/secrets).
# shellcheck disable=SC2034 # read by the scripts that source this
RUNPOD_SECRETS=(ANTHROPIC_KEY_RUNPOD_SECRET:anthropic_api_key
  HUGGINGFACE_TOKEN_RUNPOD_SECRET:huggingface_token)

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

# cloudflare PATH [CURL ARGS...] asks Cloudflare's API for PATH with the saved token, and prints its answer.
cloudflare() {
  local path=$1; shift
  curl -s --max-time 15 -H @- "$@" "https://api.cloudflare.com/client/v4/$path" <<< "authorization: Bearer $(key cloudflare-api-token)"
}

# Where Stripe tells the Front desk of each payment, as the Front desk's startup names its path.
STRIPE_WEBHOOK_URL="https://$DOMAIN/stripe"

# stripe PATH [CURL ARGS...] asks Stripe's API for PATH with the saved test secret key, and prints its answer.
stripe() {
  local path=$1; shift
  curl -s --max-time 15 -H @- "$@" "https://api.stripe.com/v1/$path" <<< "authorization: Bearer $(key stripe-test-secret-key)"
}

# Whether Stripe accepts the saved test key.
stripe_key_works() { stripe balance | jq -e '.object == "balance"' >/dev/null 2>&1; }

# The id of the Stripe webhook that tells STRIPE_WEBHOOK_URL of each paid Checkout page; empty if there is none.
stripe_webhook() {
  stripe "webhook_endpoints?limit=100" | jq -r --arg url "$STRIPE_WEBHOOK_URL" \
    '[.data[]? | select(.url == $url and (.enabled_events | index("checkout.session.completed")))][0].id // empty' 2>/dev/null
}

# Where Google sends a person who has signed in, as its sign-in client lists it.
SIGNED_IN_URL="https://$DOMAIN/signed-in"

# Whether Google accepts the saved client ID and secret together: it refuses a made-up code from a real client as a bad
# grant, and a wrong client as a bad client.
google_client_works() {
  key voicewell-google-client-id >/dev/null && key voicewell-google-client-secret >/dev/null || return 1
  key voicewell-google-client-secret | tr -d '\n' | curl -s --max-time 15 https://oauth2.googleapis.com/token \
    --data-urlencode "client_id=$(key voicewell-google-client-id)" --data-urlencode "client_secret@-" \
    --data-urlencode "code=check-accounts" --data-urlencode "redirect_uri=$SIGNED_IN_URL" \
    --data-urlencode "grant_type=authorization_code" | grep -qE 'invalid_grant|redirect_uri_mismatch'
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

# The Front desk's disk, which holds its database, as fly.toml mounts it.
front_desk_disk() { sed -n 's/^source = "\(.*\)"$/\1/p' "$ACCOUNTS_REPO/fly.toml"; }

# Whether the Front desk's app has its disk.
front_desk_disk_made() {
  fly volumes list -a "$(front_desk_app)" --json 2>/dev/null \
    | jq -e --arg disk "$(front_desk_disk)" 'any(.[]; .name == $disk)' >/dev/null
}

# Whether the domain reaches the Front desk: it serves the same Phone page as the Front desk's own Fly address, in
# whichever version is deployed.
domain_reaches_front_desk() {
  local served
  served=$(curl -fsS --max-time 30 "https://$DOMAIN/" 2>/dev/null) || return 1
  [[ -n "$served" && "$served" == "$(curl -fsS --max-time 30 "https://$(front_desk_app).fly.dev/" 2>/dev/null)" ]]
}

# Whether GitHub holds the key that deploys the Front desk.
github_holds_deploy_key() { gh secret list 2>/dev/null | grep -q '^FLY_API_TOKEN\b'; }

# The Benchmark's folder on the Mac, in the main checkout, whichever checkout asks.
benchmark_folder() { echo "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/benchmark-data"; }
