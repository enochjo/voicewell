#!/usr/bin/env bash
# `scripts/accounts check`: proves every outside account Voicewell needs is ready, by one cheap real call to each; exits 1 if
# any isn't. It spends nothing, never prints a key and changes nothing. Given an account, it checks only that one.
# shellcheck disable=SC2329 # each check_ function is called by its account's name, from ACCOUNTS
set -uo pipefail
# shellcheck source=scripts/shared_shell/accounts.sh
source "$(dirname "$0")/../shared_shell/accounts.sh"

ACCOUNTS=(github fly front-desk domain cloudflare runpod runpod-secrets anthropic
  hugging-face google tigris stripe desk)
TIGRIS=https://fly.storage.tigris.dev

failed=0
ok()  { printf '✅ %-16s %s\n' "$1" "$2"; }
bad() { printf '❌ %-16s %s\n' "$1" "$2"; failed=1; }
# The HTTP status of a GET whose one secret header comes on stdin, so no key reaches the process list.
status() { curl -s -o /dev/null -w '%{http_code}' --max-time 15 -H @- "$@"; }
# need LABEL KEY... tells whether the Keychain holds every KEY, and says which it lacks.
need() {
  local label=$1 name; shift
  for name in "$@"; do
    [[ -n "$(key "$name")" ]] || { bad "$label" "no '$name' in the Keychain: run scripts/accounts set-up"; return 1; }
  done
}

check_github() {
  if gh auth status >/dev/null 2>&1 && gh repo view enochjo/voicewell >/dev/null 2>&1; then
    ok GitHub "signed in, enochjo/voicewell reachable"
  else
    bad GitHub "gh isn't signed in or can't see enochjo/voicewell: run gh auth login"
  fi
}

check_fly() {
  local who
  if who=$(fly auth whoami 2>/dev/null); then ok Fly.io "signed in as $who"
  else bad Fly.io "fly isn't signed in: run fly auth login"; fi
}

# The Front desk's app holds every setting the Front desk reads and its database's disk, and GitHub the key that deploys it.
check_front_desk() {
  local app read_there unlisted held missing
  app=$(front_desk_app)
  read_there=$(cd "$ACCOUNTS_REPO" && uv run --locked python -c 'import dataclasses
from voicewell.front_desk.main import FrontDeskSettings
print(*(f.name.upper() for f in dataclasses.fields(FrontDeskSettings)), sep="\n")' 2>/dev/null | sort)
  unlisted=$(comm -23 <(printf '%s\n' "$read_there") <(settings_of desk | sort) | xargs)
  held=$(front_desk_settings_held | sort)
  missing=$(comm -23 <(printf '%s\n' "$read_there") <(printf '%s\n' "$held") | xargs)
  if [[ -z "$read_there" ]]; then bad "Front desk" "can't read the Front desk's settings: run scripts/set-up"
  elif [[ -n "$unlisted" ]]; then
    bad "Front desk" "it reads $unlisted, which set-up never sends: add it to SETTINGS in scripts/shared_shell/accounts.sh"
  elif [[ -z "$held" ]]; then bad "Front desk" "Fly has no app $app with settings: run scripts/accounts set-up"
  elif [[ -n "$missing" ]]; then bad "Front desk" "$app lacks $missing: run scripts/accounts set-up"
  elif ! front_desk_disk_made; then bad "Front desk" "$app has no disk for its database: run scripts/accounts set-up"
  elif ! github_holds_deploy_key; then
    bad "Front desk" "GitHub doesn't hold FLY_API_TOKEN: run scripts/accounts set-up"
  elif ! domain_reaches_front_desk; then
    bad "Front desk" "$DOMAIN doesn't reach $app yet: merge its deploy, then run scripts/accounts set-up"
  else ok "Front desk" "$app holds every setting and its disk, GitHub its deploy key, and $DOMAIN reaches it"; fi
}

check_domain() {
  if dig +short NS "$DOMAIN" @1.1.1.1 | grep -qi cloudflare; then ok Domain "$DOMAIN is run by Cloudflare"
  else bad Domain "$DOMAIN isn't served by Cloudflare's nameservers"; fi
}

# The Front desk makes each session's address with this token, as a tunnel and a DNS record; staging it on Fly is
# checked with the Front desk's other settings.
check_cloudflare() {
  local zone account
  need Cloudflare cloudflare-api-token || return 0
  zone=$(cloudflare_zone)
  account=$(cloudflare_account)
  if [[ -z "$zone" ]] || [[ "$(cloudflare "zones/$zone/dns_records?per_page=1" -o /dev/null -w '%{http_code}')" != 200 ]]; then
    bad Cloudflare "the token can't read $DOMAIN's DNS: make it again with scripts/accounts set-up"
  elif [[ "$(cloudflare "accounts/$account/cfd_tunnel?per_page=1" -o /dev/null -w '%{http_code}')" != 200 ]]; then
    bad Cloudflare "the token can't reach the account's tunnels: add Cloudflare Tunnel Edit with scripts/accounts set-up"
  else ok Cloudflare "the token can reach $DOMAIN's DNS and the account's tunnels"; fi
}

check_runpod() {
  need Runpod runpod-api-key || return 0
  # Called directly, as this runs before the app's code is installed. Only an All-access key may run commands on a
  # GPU: a restricted key with Pods read and write was refused them.
  if [[ "$(status https://api.runpod.io/v2/account <<< "authorization: Bearer $(key runpod-api-key)")" == 200 ]]; then
    ok Runpod "the key has All access, so it can run commands on a GPU"
  else bad Runpod "Runpod refuses the key, or it isn't an All-access key: make one with scripts/accounts set-up"; fi
}

# A RunPod secret's value can't be read back, which is expected; checks each holds the Keychain's key all the same.
check_runpod_secrets() {
  local held name wrong=()
  need "Runpod secrets" runpod-api-key || return 0
  held=$(runpod_secrets_held)
  for name in $(keys_in_runpod_secrets); do
    runpod_secret_current "$name" "$held" || wrong+=("$(runpod_secret_name "$name")")
  done
  if (( ${#wrong[@]} )); then
    bad "Runpod secrets" "RunPod lacks ${wrong[*]}, or holds an older key than the Keychain: run scripts/accounts set-up"
  else ok "Runpod secrets" "RunPod holds each key a session's GPU reads, by name, each the Keychain's own"; fi
}

check_anthropic() {
  need Anthropic anthropic-api-key || return 0
  # The model the shipped Config asks Haiku as.
  local haiku
  haiku=$(cd "$ACCOUNTS_REPO" && uv run --locked python -c \
    'from voicewell.session.config import shipped_config; print(shipped_config().translation.model)')
  if [[ "$(status -H 'anthropic-version: 2023-06-01' "https://api.anthropic.com/v1/models/$haiku" \
      <<< "x-api-key: $(key anthropic-api-key)")" != 200 ]]; then
    bad Anthropic "Anthropic refuses the key, or it can't reach $haiku: make one with scripts/accounts set-up"
    return 0
  fi
  ok Anthropic "the key reaches $haiku"
}

check_hugging_face() {
  need "Hugging Face" huggingface-token || return 0
  if [[ "$(status https://huggingface.co/api/whoami-v2 <<< "authorization: Bearer $(key huggingface-token)")" == 200 ]]; then
    ok "Hugging Face" "the token is accepted"
  else bad "Hugging Face" "Hugging Face refuses the token: make one with scripts/accounts set-up"; fi
}

check_google() {
  need Google voicewell-google-client-id voicewell-google-client-secret voicewell-owner-email || return 0
  if google_client_works; then ok Google "the sign-in client is accepted"
  else bad Google "Google refuses the client ID and secret together: make a client with scripts/accounts set-up"; fi
}

check_tigris() {
  need Tigris tigris-home-bucket tigris-home-key-id tigris-home-secret || return 0
  if [[ "$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 --aws-sigv4 'aws:amz:auto:s3' -K - \
      "$TIGRIS/$(key tigris-home-bucket)?list-type=2&max-keys=1" \
      <<< "user = \"$(key tigris-home-key-id):$(key tigris-home-secret)\"")" == 200 ]]; then
    ok Tigris "the key can read the bucket"
  else bad Tigris "Tigris refuses the key for the bucket: make one with scripts/accounts set-up"; fi
}

check_stripe() {
  need Stripe stripe-test-secret-key || return 0
  if [[ "$(key stripe-test-secret-key)" != [sr]k_test_* ]]; then
    bad Stripe "the saved key isn't a test-mode key; only test keys are used until launch"
  elif ! stripe_key_works; then
    bad Stripe "Stripe refuses the key: make one with scripts/accounts set-up"
  elif [[ -z "$(stripe_webhook)" ]]; then
    bad Stripe "no webhook tells $STRIPE_WEBHOOK_URL of payments: run scripts/accounts set-up"
  elif [[ -z "$(key stripe-test-webhook-secret)" ]]; then
    bad Stripe "no 'stripe-test-webhook-secret' in the Keychain: run scripts/accounts set-up"
  else ok Stripe "the test-mode key is accepted, and its webhook tells the Front desk of payments"; fi
}

# The owner's one way to the Accounts, the sessions and the voices Groups remember, which runs on the Front desk's machine.
check_desk() {
  if "$ACCOUNTS_REPO/scripts/desk" sessions >/dev/null 2>&1; then ok Desk "scripts/desk reaches the running Front desk"
  else bad Desk "scripts/desk sessions fails: run it to see why"; fi
}

if (( $# == 0 )); then
  for account in "${ACCOUNTS[@]}"; do "check_${account//-/_}"; done
elif (( $# == 1 )) && [[ " ${ACCOUNTS[*]} " == *" $1 "* ]]; then
  "check_${1//-/_}"
else
  (IFS="|"; echo "Usage: scripts/accounts check [${ACCOUNTS[*]}]" >&2); exit 2
fi
exit "$failed"
