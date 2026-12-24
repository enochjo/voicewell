# What the commands here know of the outside accounts, sourced by each: scripts/accounts, which sets them up and checks them,
# and those that hand a program its keys.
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

# Every setting and key a program is handed: who reads it, the Front desk (desk) or scripts/bench (bench); and what it is, a
# Keychain `key`, just what it `is`, or the RunPod `secret` that holds a Keychain key, so that no key travels in a rental.
SETTINGS="
RUNPOD_API_KEY                   desk,bench  key     runpod-api-key
TIGRIS_HOME_BUCKET               desk,bench  key     tigris-home-bucket
TIGRIS_HOME_KEY_ID               desk,bench  key     tigris-home-key-id
TIGRIS_HOME_SECRET               desk,bench  key     tigris-home-secret
ANTHROPIC_API_KEY                bench       key     anthropic-api-key
HUGGINGFACE_TOKEN                bench       key     huggingface-token
ANTHROPIC_KEY_RUNPOD_SECRET      desk        secret  anthropic-api-key
HUGGINGFACE_TOKEN_RUNPOD_SECRET  desk        secret  huggingface-token
CLOUDFLARE_API_TOKEN             desk        key     cloudflare-api-token
STRIPE_SECRET_KEY                desk        key     stripe-test-secret-key
STRIPE_WEBHOOK_SECRET            desk        key     stripe-test-webhook-secret
GOOGLE_CLIENT_ID                 desk        key     voicewell-google-client-id
OWNER_EMAIL                      desk        key     voicewell-owner-email
FRONT_DESK_ADDRESS               desk        is      https://$DOMAIN
"

# settings_of READER prints the name of each setting READER, desk or bench, reads.
settings_of() { awk -v reader="$1" 'index("," $2 ",", "," reader ",") {print $1}' <<< "$SETTINGS"; }

# setting NAME prints the setting NAME, and fails if it isn't listed or the Keychain has no key for it.
setting() {
  local kind what
  read -r kind what < <(awk -v name="$1" '$1 == name {print $3, $4}' <<< "$SETTINGS") || return 1
  case $kind in
    key) key "$what" ;;
    secret) runpod_secret_name "$what" ;;
    is) printf '%s\n' "$what" ;;
  esac
}

# The Keychain keys a session's GPU reads, each from a RunPod secret, one per line.
keys_in_runpod_secrets() { awk '$3 == "secret" {print $4}' <<< "$SETTINGS"; }

# runpod_secret_name KEY prints the name of the RunPod secret that holds the Keychain key KEY: with - as _, as RunPod fills
# in no other names (docs.runpod.io/pods/templates/secrets).
runpod_secret_name() { printf '%s\n' "${1//-/_}"; }

# runpod_secret_about KEY prints the description the RunPod secret that holds the Keychain key KEY is given: a short one-way
# fingerprint of the key, as a RunPod secret can't be read back.
runpod_secret_about() {
  printf "Voicewell: the Keychain's %s, fingerprint %s" "$1" "$(key "$1" | tr -d '\n' | shasum -a 256 | cut -c1-12)"
}

# runpod_secret_current KEY HELD tells whether HELD, as runpod_secrets_held prints it, has the RunPod secret that holds the
# Keychain key KEY as it is now.
runpod_secret_current() {
  key "$1" >/dev/null && awk -F'\t' -v name="$(runpod_secret_name "$1")" -v about="$(runpod_secret_about "$1")" \
    '$2 == name && $3 == about {found = 1} END {exit !found}' <<< "$2"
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

# Where Stripe tells the Front desk of each payment, at the path front_desk/main.py names.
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

# Whether Google accepts the saved client ID and secret together: it refuses a made-up code from a real client as a bad
# grant, or for its address, which the client needn't list, and a wrong client as a bad client.
google_client_works() {
  key voicewell-google-client-id >/dev/null && key voicewell-google-client-secret >/dev/null || return 1
  key voicewell-google-client-secret | tr -d '\n' | curl -s --max-time 15 https://oauth2.googleapis.com/token \
    --data-urlencode "client_id=$(key voicewell-google-client-id)" --data-urlencode "client_secret@-" \
    --data-urlencode "code=made-up" --data-urlencode "redirect_uri=https://$DOMAIN" \
    --data-urlencode "grant_type=authorization_code" | grep -qE 'invalid_grant|redirect_uri_mismatch'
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
