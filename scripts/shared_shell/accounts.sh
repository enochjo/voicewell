#!/usr/bin/env bash
DOMAIN=voicewell.stream
ACCOUNTS_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)

key() { security find-generic-password -s "$1" -w 2>/dev/null; }

cloudflare_zone() {
  cloudflare "zones?name=$DOMAIN" \
    | jq -r '.result[0].id // empty' 2>/dev/null
}

cloudflare_account() { cloudflare "zones?name=$DOMAIN" | jq -r '.result[0].account.id // empty' 2>/dev/null; }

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

settings_of() { awk -v reader="$1" 'index("," $2 ",", "," reader ",") {print $1}' <<< "$SETTINGS"; }

setting() {
  local kind what
  read -r kind what < <(awk -v name="$1" '$1 == name {print $3, $4}' <<< "$SETTINGS") || return 1
  case $kind in
    key) key "$what" ;;
    secret) runpod_secret_name "$what" ;;
    is) printf '%s\n' "$what" ;;
  esac
}

keys_in_runpod_secrets() { awk '$3 == "secret" {print $4}' <<< "$SETTINGS"; }

runpod_secret_name() { printf '%s\n' "${1//-/_}"; }

runpod_secret_about() {
  printf "Voicewell: the Keychain's %s, fingerprint %s" "$1" "$(key "$1" | tr -d '\n' | shasum -a 256 | cut -c1-12)"
}

runpod_secret_current() {
  key "$1" >/dev/null && awk -F'\t' -v name="$(runpod_secret_name "$1")" -v about="$(runpod_secret_about "$1")" \
    '$2 == name && $3 == about {found = 1} END {exit !found}' <<< "$2"
}

runpod_graphql() {
  curl -s --max-time 15 -H @- -H 'content-type: application/json' https://api.runpod.io/graphql --data @<(printf '%s' "$1") \
    <<< "authorization: Bearer $(key runpod-api-key)"
}

runpod_secrets_held() {
  runpod_graphql '{"query":"{ myself { secrets { id name description } } }"}' \
    | jq -r '.data.myself.secrets[]? | [.id, .name, .description // ""] | @tsv' 2>/dev/null
}

cloudflare() {
  local path=$1; shift
  curl -s --max-time 15 -H @- "$@" "https://api.cloudflare.com/client/v4/$path" <<< "authorization: Bearer $(key cloudflare-api-token)"
}

said_by_python() { (cd "$ACCOUNTS_REPO" && uv run --locked python -c "$1"); }

stripe_webhook_url() {
  local path
  path=$(said_by_python 'from voicewell.front_desk.main import STRIPE_PATH; print(STRIPE_PATH)') || return 1
  printf 'https://%s%s\n' "$DOMAIN" "$path"
}

stripe_webhook_event() {
  said_by_python 'from voicewell.front_desk.credits.stripe.adapter import PAID_AT_CHECKOUT; print(PAID_AT_CHECKOUT)'
}

stripe() {
  local path=$1; shift
  curl -s --max-time 15 -H @- "$@" "https://api.stripe.com/v1/$path" <<< "authorization: Bearer $(key stripe-test-secret-key)"
}

is_stripe_test_key() { [[ "$1" == [sr]k_test_* ]]; }

stripe_key_works() { stripe balance | jq -e '.object == "balance"' >/dev/null 2>&1; }

stripe_webhook() {
  local url event
  url=$(stripe_webhook_url) && event=$(stripe_webhook_event) || return 1
  stripe "webhook_endpoints?limit=100" | jq -r --arg url "$url" --arg event "$event" \
    '[.data[]? | select(.url == $url and (.enabled_events | index($event)))][0].id // empty' 2>/dev/null
}

google_client_works() {
  key voicewell-google-client-id >/dev/null && key voicewell-google-client-secret >/dev/null || return 1
  key voicewell-google-client-secret | tr -d '\n' | curl -s --max-time 15 https://oauth2.googleapis.com/token \
    --data-urlencode "client_id=$(key voicewell-google-client-id)" --data-urlencode "client_secret@-" \
    --data-urlencode "code=made-up" --data-urlencode "redirect_uri=https://$DOMAIN" \
    --data-urlencode "grant_type=authorization_code" | grep -qE 'invalid_grant|redirect_uri_mismatch'
}

front_desk_app() { sed -n 's/^app = "\(.*\)"$/\1/p' "$ACCOUNTS_REPO/fly.toml"; }

front_desk_settings_held() {
  fly secrets list -a "$(front_desk_app)" --json 2>/dev/null \
    | jq -r '.[].name' 2>/dev/null
}

front_desk_disk() { sed -n 's/^source = "\(.*\)"$/\1/p' "$ACCOUNTS_REPO/fly.toml"; }

front_desk_disk_made() {
  fly volumes list -a "$(front_desk_app)" --json 2>/dev/null \
    | jq -e --arg disk "$(front_desk_disk)" 'any(.[]; .name == $disk)' >/dev/null
}

domain_reaches_front_desk() {
  local served
  served=$(curl -fsS --max-time 30 "https://$DOMAIN/" 2>/dev/null) || return 1
  [[ -n "$served" && "$served" == "$(curl -fsS --max-time 30 "https://$(front_desk_app).fly.dev/" 2>/dev/null)" ]]
}

github_holds_deploy_key() { gh secret list 2>/dev/null | grep -q '^FLY_API_TOKEN\b'; }

benchmark_folder() { echo "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/benchmark-data"; }
