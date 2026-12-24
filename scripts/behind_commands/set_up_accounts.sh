#!/usr/bin/env bash
# `scripts/accounts set-up`: walks the owner, step by step, through setting up every outside account Voicewell needs, saving
# its keys in the Mac's Keychain. Made with the /wizard skill: its library is above the STAGES marker, the steps below.

set -euo pipefail

# ── Wizard library: the same in every wizard ──────────────────────────────

if [[ -t 1 ]] && command -v tput >/dev/null 2>&1 && [[ "$(tput colors 2>/dev/null || echo 0)" -ge 8 ]]; then
  BOLD=$(tput bold); DIM=$(tput dim); RESET=$(tput sgr0)
  BLUE=$(tput setaf 4); GREEN=$(tput setaf 2); YELLOW=$(tput setaf 3)
else
  BOLD=""; DIM=""; RESET=""; BLUE=""; GREEN=""; YELLOW=""
fi

# Author sets this at the top of the stages section.
TOTAL_STAGES=0

_STAGE_INDEX=0
WRITTEN_SECRET=() # secret NAMEs set this run
SKIPPED=()        # things we couldn't do (e.g. gh missing)

# _clear wipes the terminal so only the current step is on screen. No-op when
# output isn't a terminal, so piped logs stay readable.
_clear() {
  [[ -t 1 ]] || return 0
  if command -v tput >/dev/null 2>&1 && tput clear 2>/dev/null; then return 0; fi
  printf '\033[2J\033[3J\033[H'
}

# banner "Title" shows the opening frame: what this wizard does.
banner() {
  _clear
  printf '\n%s%s  %s%s\n' "$BOLD" "$BLUE" "$1" "$RESET"
  printf '%s  %s stages%s\n\n' "$DIM" "$TOTAL_STAGES" "$RESET"
  printf '%s  You drive the browser; this wizard tells you exactly what to do and\n' "$DIM"
  printf '  captures the values you copy back. Stop any time with Ctrl-C and re-run\n'
  printf '  later, since it remembers values already saved.%s\n' "$RESET"
  pause "Ready to start?"
}

# stage "Name" clears the screen, then announces a stage and shows progress.
# Clearing keeps only the current step on screen.
stage() {
  _clear
  _STAGE_INDEX=$((_STAGE_INDEX + 1))
  printf '\n%s%s▸ Stage %s/%s · %s%s\n' \
    "$BOLD" "$BLUE" "$_STAGE_INDEX" "$TOTAL_STAGES" "$1" "$RESET"
}

# say "..." prints a plain instruction line.
say()  { printf '  %s\n' "$1"; }
# step "..." is a numbered-feeling action the human takes in the browser.
step() { printf '  %s•%s %s\n' "$BLUE" "$RESET" "$1"; }
note() { printf '  %s%s%s\n' "$DIM" "$1" "$RESET"; }
warn() { printf '  %s⚠ %s%s\n' "$YELLOW" "$1" "$RESET"; }

# open_url URL opens it in the human's browser, cross-platform incl. WSL.
open_url() {
  local url="$1"
  printf '  %s↗ opening%s %s\n' "$GREEN" "$RESET" "$url"
  { if   command -v wslview     >/dev/null 2>&1; then wslview "$url"
    elif command -v explorer.exe >/dev/null 2>&1; then explorer.exe "$url"
    elif command -v xdg-open    >/dev/null 2>&1; then xdg-open "$url"
    elif command -v open        >/dev/null 2>&1; then open "$url"
    else false; fi
  } >/dev/null 2>&1 || warn "couldn't open a browser, so visit it manually: $url"
}

# pause "msg" waits for the human to confirm they've done the manual part.
pause() {
  printf '  %s%s%s ' "$DIM" "${1:-Press Enter to continue}" "$RESET"
  read -r _ || true
}

# ask KEY "Prompt" reads a value into $KEY. Visible input (non-secret), edited
# with Readline. Fails at EOF with no input.
ask() {
  local key="$1" prompt="$2" input="" s=$'\001' e=$'\002'
  # Readline needs the colour codes wrapped in \001..\002 to place the cursor.
  read -e -r -p "  $s$BOLD$e$prompt$s$RESET$e " input || [[ -n "$input" ]] || return 1
  printf -v "$key" '%s' "$input"
}

# ask_secret KEY "Prompt" is like ask, but input is hidden.
ask_secret() {
  local key="$1" prompt="$2" input="" rc=0
  printf '  %s%s%s ' "$BOLD" "$prompt" "$RESET"
  read -rs input || rc=1
  printf '\n'
  if (( rc )) && [[ -z "$input" ]]; then return 1; fi
  printf -v "$key" '%s' "$input"
}

# set_secret NAME VALUE sets a GitHub Actions repo secret via gh. Falls back
# to a warning (and records it) if gh is unavailable or unauthenticated.
set_secret() {
  local name="$1" value="$2"
  if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    if printf '%s' "$value" | gh secret set "$name" >/dev/null 2>&1; then
      WRITTEN_SECRET+=("$name")
      printf '  %s✓ set%s GitHub secret %s\n' "$GREEN" "$RESET" "$name"
      return
    fi
  fi
  SKIPPED+=("GitHub secret $name (set it manually: gh secret set $name)")
  warn "skipped GitHub secret $name: gh not ready; set it later"
}

# finish clears, then shows a closing summary of everything configured.
finish() {
  _clear
  printf '\n%s%s  ✓ Setup complete%s\n' "$BOLD" "$GREEN" "$RESET"
  (( ${#WRITTEN_SECRET[@]} )) && note "set ${#WRITTEN_SECRET[@]} GitHub secret(s): ${WRITTEN_SECRET[*]}"
  if (( ${#SKIPPED[@]} )); then
    printf '\n'; warn "still to do by hand:"
    for s in "${SKIPPED[@]}"; do note "  - $s"; done
  fi
  printf '\n'
}

# ── STAGES: one stage() per step, TOTAL_STAGES of them ─────────────────────
# Every stage stays inside run_wizard: bash parses it whole before the first prompt, so an edit mid-run can't break it.

# Keys live in the Mac's Keychain, never in a file in the repo; `scripts/accounts check` reads them there.
to_keychain() {
  security add-generic-password -U -s "$1" -a "$USER" -w "$2"
  printf '  %s✓ saved%s %s in the Mac Keychain\n' "$GREEN" "$RESET" "$1"
}
# The domain, the Keychain, the Front desk's app and what it holds are known to scripts/shared_shell/accounts.sh alone.
# shellcheck source=scripts/shared_shell/accounts.sh
source "$(dirname "$0")/../shared_shell/accounts.sh"
# paste_key NAME "Prompt" asks, hidden, until something is pasted, and saves it in the Keychain as NAME.
paste_key() {
  local pasted=""
  until ask_secret pasted "$2" && [[ -n "$pasted" ]]; do :; done
  to_keychain "$1" "$pasted"
}
# paste_google_client asks for the Google sign-in client's ID, shown, and secret, hidden, until each is given, and
# saves them in the Keychain as voicewell-google-client-id and voicewell-google-client-secret.
paste_google_client() {
  local id=""
  until ask id "Paste the Client ID:" && [[ -n "$id" ]]; do :; done
  to_keychain voicewell-google-client-id "$id"
  paste_key voicewell-google-client-secret "Paste the Client secret (hidden):"
}
# paste_tigris_key asks for the name of the Home shelf's Tigris bucket, shown, and a key to it, hidden, until each is
# given, and saves them in the Keychain as tigris-home-bucket, tigris-home-key-id and tigris-home-secret.
# shellcheck disable=SC2329 # run by its name, through paste_until_works
paste_tigris_key() {
  local bucket=""
  until ask bucket "The bucket's name:" && [[ -n "$bucket" ]]; do :; done
  to_keychain tigris-home-bucket "$bucket"
  paste_key tigris-home-key-id "Paste the Access Key ID (hidden):"
  paste_key tigris-home-secret "Paste the Secret Access Key (hidden):"
}
# works ACCOUNT asks `scripts/accounts check`, the one probe of each account, whether ACCOUNT is ready.
works() { "$ACCOUNTS_REPO/scripts/accounts" check "$1" >/dev/null; }
# paste_until_works ACCOUNT REFUSED ACCEPTED PASTE... runs PASTE, which saves ACCOUNT's keys, until ACCOUNT works, warning
# REFUSED, each line of it, before each new try, then says ACCEPTED.
paste_until_works() {
  local account=$1 refused=$2 accepted=$3 line; shift 3
  "$@"
  until works "$account"; do
    while IFS= read -r line; do warn "$line"; done <<< "$refused"
    "$@"
  done
  printf '  %s✓ %s%s\n' "$GREEN" "$accepted" "$RESET"
}

# stage_settings stages every setting the Front desk reads on Fly, by its standard input, so no value reaches the process
# list. They go live with the next deploy. With any missing it stages none, as an empty one would replace one that works.
stage_settings() {
  local name value lines="" missing=()
  for name in $(settings_of desk); do
    value=$(setting "$name") || value=""
    if [[ -n "$value" ]]; then lines+="$name=$value"$'\n'; else missing+=("$name"); fi
  done
  if (( ${#missing[@]} )); then
    warn "The Keychain has no key for ${missing[*]}, so nothing was sent to the Front desk. Run this again for the stages that make them."
    SKIPPED+=("the Front desk's settings: ${missing[*]} missing")
    return
  fi
  printf '%s' "$lines" | fly secrets import --stage -a "$(front_desk_app)" >/dev/null
  printf '  %s✓ staged%s every setting on the Front desk: %s\n' "$GREEN" "$RESET" "$(settings_of desk | xargs)"
}

# put_dns_record TYPE NAME CONTENT PROXIED sets NAME's DNS record of TYPE to CONTENT, proxied by Cloudflare or not.
put_dns_record() {
  local zone record body
  zone=$(cloudflare_zone)
  record=$(cloudflare "zones/$zone/dns_records?type=$1&name=$2" | jq -r '.result[0].id // empty')
  # Cloudflare sets a proxied record's TTL itself, which 1 asks for.
  body=$(jq -nc --arg type "$1" --arg name "$2" --arg content "$3" --argjson proxied "$4" \
    '{type: $type, name: $name, content: $content, proxied: $proxied, ttl: (if $proxied then 1 else 60 end)}')
  if [[ -n "$record" ]]; then
    cloudflare "zones/$zone/dns_records/$record" -f -X PUT -H 'content-type: application/json' --data "$body" >/dev/null
  else cloudflare "zones/$zone/dns_records" -f -X POST -H 'content-type: application/json' --data "$body" >/dev/null; fi
}

# point_domain TYPE ADDRESS sets the domain's own DNS record of TYPE to ADDRESS, unproxied, as Fly's certificate needs.
point_domain() {
  put_dns_record "$1" "$DOMAIN" "$2" false
  printf '  %s✓ pointed%s %s %s at %s\n' "$GREEN" "$RESET" "$DOMAIN" "$1" "$2"
}

# put_runpod_secrets gives RunPod each session secret the Keychain holds and RunPod lacks or holds stale, replacing a
# stale one, as RunPod can't change a secret's value.
put_runpod_secrets() {
  local held secret name id body
  held=$(runpod_secrets_held)
  for secret in $(keys_in_runpod_secrets); do
    name=$(runpod_secret_name "$secret")
    if runpod_secret_current "$secret" "$held"; then continue; fi
    while read -r id; do
      runpod_graphql "$(jq -nc --arg id "$id" '{query: "mutation($id: ID!) { secretDelete(id: $id) }", variables: {id: $id}}')" >/dev/null
    done < <(awk -F'\t' -v n="$name" '$2 == n {print $1}' <<< "$held")
    body=$(jq -nc --arg name "$name" --arg value "$(key "$secret")" --arg about "$(runpod_secret_about "$secret")" \
      '{query: "mutation($i: SecretCreateInput!) { secretCreate(input: $i) { id } }",
        variables: {i: {name: $name, value: $value, description: $about}}}')
    runpod_graphql "$body" | jq -e '.data.secretCreate.id' >/dev/null \
      && printf '  %s✓ saved%s %s as a RunPod secret\n' "$GREEN" "$RESET" "$name"
  done
}

# register_stripe_webhook has Stripe tell STRIPE_WEBHOOK_URL of each paid Checkout page, saving its signing secret as
# stripe-test-webhook-secret; Stripe shows it only once, so a webhook whose secret the Keychain lacks is replaced.
register_stripe_webhook() {
  local held made
  held=$(stripe_webhook)
  if [[ -n "$held" ]] && key stripe-test-webhook-secret >/dev/null; then return 0; fi
  [[ -z "$held" ]] || stripe "webhook_endpoints/$held" -X DELETE >/dev/null
  made=$(stripe webhook_endpoints -X POST --data-urlencode "url=$STRIPE_WEBHOOK_URL" \
    --data-urlencode 'enabled_events[]=checkout.session.completed' \
    --data-urlencode 'description=Voicewell: adds the Credits each payment bought')
  if [[ -z "$(jq -r '.secret // empty' <<< "$made")" ]]; then warn "Stripe wouldn't register the webhook."; return 1; fi
  to_keychain stripe-test-webhook-secret "$(jq -r '.secret' <<< "$made")"
  printf '  %s✓ registered%s the Stripe webhook to %s\n' "$GREEN" "$RESET" "$STRIPE_WEBHOOK_URL"
}

run_wizard() {

TOTAL_STAGES=11

banner "Voicewell: the accounts set up by hand"

stage "RunPod: a key with All access"
if works runpod; then
  say "RunPod's key is already saved and has All access. Nothing to do here."
else
  say "This key rents the GPUs, runs the app's software on them and ends them."
  say "It needs All access: a restricted key, even with Pods read and write, can't run commands on a GPU."
  open_url "https://console.runpod.io/user/settings"
  step "Under API Keys, click Create API Key. Name: voicewell"
  step "Permissions: All. Then Create, and copy the key."
  paste_until_works runpod "RunPod refuses that key, or it isn't an All-access key. Make one with All, then paste it again." \
    "RunPod accepts the key, with All access" paste_key runpod-api-key "Paste the key (hidden):"
fi
pause

stage "Stripe: a test-mode account"
if stripe_key_works; then
  say "Stripe's test key is already saved and works. Nothing to do here."
else
  say "Credits are bought through Stripe's test mode until launch: test cards, no real money."
  say "You need only an email and password. Skip business details and bank info for now."
  open_url "https://dashboard.stripe.com/register"
  step "Create the account (or sign in if you already have one) and verify your email."
  step "If Stripe asks you to activate payments, choose to skip it or do it later."
  pause "Press Enter once you're in the Stripe dashboard"
fi

stage "Stripe: the test key"
if stripe_key_works; then
  say "Already done."
else
  open_url "https://dashboard.stripe.com/test/apikeys"
  note "If Stripe talks about a 'Sandbox', that is its test mode. Keys with _test_ in them are the right ones."
  step "On the Secret key row, click Reveal test key, then copy it (starts sk_test_)."
  until ask_secret SK "Paste the secret key (hidden):" && [[ "$SK" == sk_test_* ]]; do warn "That doesn't start with sk_test_."; done
  to_keychain stripe-test-secret-key "$SK"
  until stripe_key_works; do
    warn "Stripe doesn't accept that secret key. Copy it again."
    until ask_secret SK "Paste the secret key (hidden):" && [[ "$SK" == sk_test_* ]]; do :; done
    to_keychain stripe-test-secret-key "$SK"
  done
  printf '  %s✓ Stripe accepts the test key%s\n' "$GREEN" "$RESET"
fi
pause

stage "Cloudflare: a token limited to voicewell.stream"
if works cloudflare; then
  say "Cloudflare's token is already saved and works. Nothing to do here."
else
  say "The Front desk uses this to give each session its own address, a tunnel and a DNS record on voicewell.stream."
  say "It can't touch billing, other domains, or your account."
  open_url "https://dash.cloudflare.com/profile/api-tokens"
  step "Create Token. Token name: Voicewell agents"
  step "Permission policies: Start from scratch (Custom), not a template. It offers Account, Zone and User policies."
  step "Zone policy: add Zone Read and DNS Edit, for the specific zone voicewell.stream only."
  step "Then an Account policy: add Cloudflare Tunnel Edit, for your account. No User policy."
  note "Edit may be called Write. The review page should list just these three permissions."
  step "Token expiration: No expiration. Client IP address filtering: leave empty."
  step "Review token > Create, then Copy."
  paste_until_works cloudflare "That token can't reach voicewell.stream's DNS or the account's tunnels. Check its Zone Read, DNS Edit and
Cloudflare Tunnel Edit rows, then paste it again." \
    "Cloudflare accepts the token" paste_key cloudflare-api-token "Paste the token (hidden):"
fi
pause

stage "Hugging Face: a read-only token"
if works hugging-face; then
  say "Hugging Face's token is already saved and works. Nothing to do here."
else
  say "A GPU downloads the speech models from Hugging Face as it starts, with this token."
  say "It only reads: it can't change anything on your Hugging Face account."
  open_url "https://huggingface.co/settings/tokens"
  step "Create new token. Token type: Read. Name: voicewell. Create token, then copy it."
  paste_until_works hugging-face "Hugging Face refuses that token. Copy it again." \
    "Hugging Face accepts the token" paste_key huggingface-token "Paste the token (hidden):"
fi
pause

stage "Anthropic: a key that reaches Claude"
if works anthropic; then
  say "Anthropic's key is already saved and works. Nothing to do here."
else
  say "This key lets Voicewell call Claude, Anthropic's AI."
  open_url "https://console.anthropic.com/settings/keys"
  step "Create Key. Name: voicewell. Add, then copy the key (starts sk-ant-)."
  paste_until_works anthropic "Anthropic refuses that key, or it can't reach Claude Haiku. Copy it again, or make one that can." \
    "Anthropic accepts the key" paste_key anthropic-api-key "Paste the key (hidden):"
fi
pause

stage "Google: sign-in with Google, for anyone"
if google_client_works; then
  say "Google's sign-in client is already saved and works."
else
  say "Everyone signs in to Voicewell with Google."
  open_url "https://console.cloud.google.com/auth/overview"
  step "Pick or create a project named Voicewell. If Google asks you to get started: app name Voicewell, your email."
  step "Audience: External."
  step "Clients > Create client. Application type: Web application. Name: Voicewell."
  step "Leave Authorized redirect URIs empty. Create."
  paste_google_client
  until google_client_works; do
    warn "Google refuses that client ID and secret together. Copy both from the client again."
    paste_google_client
  done
  printf '  %s✓ Google accepts the sign-in client%s\n' "$GREEN" "$RESET"
fi
if [[ -n "$(key voicewell-owner-email)" ]]; then
  say "Sign-in is open to anyone, and your Google email is saved as the owner's: $(key voicewell-owner-email)."
else
  say "The Phone page shows Google's own sign-in button, which works only on the addresses you list."
  open_url "https://console.cloud.google.com/auth/clients"
  step "Open the Voicewell client. Under Authorized JavaScript origins, add these three, then Save:"
  step "  https://$DOMAIN"
  step "  http://localhost"
  step "  http://localhost:8080"
  open_url "https://console.cloud.google.com/auth/audience"
  step "Under Publishing status, click Publish app, so it is In production and anyone can sign in."
  note "Voicewell asks Google only for a name and email, so Google needs no verification for this."
  say "Your Google email names your Account as the owner's: while Stripe is in test mode, only it is offered Buy."
  owner_email=""
  until ask owner_email "Your own Google email:" && [[ -n "$owner_email" ]]; do :; done
  to_keychain voicewell-owner-email "$owner_email"
fi
pause

stage "Tigris: a key to the Home shelf"
if works tigris; then
  say "Tigris's key is already saved and can read the Home shelf. Nothing to do here."
else
  say "The Home shelf is a Tigris bucket. It holds a copy of the Front desk's database, and the Benchmark's files."
  open_url "https://console.tigris.dev"
  note "If your Tigris account came through Fly, sign in with Fly."
  step "Under Buckets, find the Home shelf's bucket. If there is none yet, create one and keep it private."
  step "Under Access Keys, create one named voicewell with Editor access to that bucket only."
  step "Copy its Access Key ID and Secret Access Key. Tigris shows the secret only once."
  paste_until_works tigris "Tigris refuses that key for that bucket. Check the bucket's name and the key's Editor access, then try again." \
    "Tigris accepts the key for the Home shelf" paste_tigris_key
fi
pause

stage "RunPod: the keys each session's GPU reads, as RunPod secrets"
if works runpod-secrets; then
  say "RunPod already holds every session key, each matching the Keychain. Nothing to do here."
else
  say "A session's GPU reads the Anthropic key from a RunPod secret, so no account-wide key"
  say "travels with a rental. RunPod never shows a secret again, even to you, which is expected."
  put_runpod_secrets
  if works runpod-secrets; then printf '  %s✓ RunPod holds every session key%s\n' "$GREEN" "$RESET"
  else warn "RunPod didn't take every secret: scripts/accounts check runpod-secrets says why."; fi
fi
pause

stage "Fly: the Front desk's settings, and GitHub's key to deploy it"
say "The Front desk's settings and secrets live on Fly; GitHub holds only a key that deploys it."
say "Run this stage again whenever a setting or a key changes."
app=$(front_desk_app)
fly status -a "$app" >/dev/null 2>&1 || fly apps create "$app" --org personal
register_stripe_webhook
stage_settings
# The disk its database lives on, beside its one machine, in fly.toml's region.
if ! front_desk_disk_made; then
  fly volumes create "$(front_desk_disk)" -a "$app" --region "$(sed -n 's/^primary_region = "\(.*\)"$/\1/p' "$ACCOUNTS_REPO/fly.toml")" \
    --size 1 --yes >/dev/null
  printf '  %s✓ made%s the disk the Front desk keeps its database on\n' "$GREEN" "$RESET"
fi
note "Staged settings go live with the next deploy."
note "To make them live now, whatever is running: fly secrets deploy -a $app"
if github_holds_deploy_key; then
  say "GitHub already holds the Front desk's deploy key."
else
  set_secret FLY_API_TOKEN "$(fly tokens create deploy -a "$app" -n github-deploy)"
fi
pause

stage "voicewell.stream: the Front desk"
if domain_reaches_front_desk; then
  say "voicewell.stream already reaches the Front desk."
elif [[ "$(fly machines list -a "$app" --json | jq '[.[] | select(.state == "started")] | length')" == 0 ]]; then
  warn "The Front desk isn't running on Fly yet. Merge the pull request that deploys it, wait for its run on"
  warn "GitHub to finish, then run scripts/accounts set-up again."
else
  say "Pointing voicewell.stream at $app. Nobody can reach the Front desk for a minute or two meanwhile."
  ips=$(fly ips list -a "$app" --json)
  jq -e '.[] | select(.Type == "v6")' <<< "$ips" >/dev/null || fly ips allocate-v6 -a "$app" >/dev/null
  jq -e '.[] | select(.Type == "shared_v4")' <<< "$ips" >/dev/null || fly ips allocate-v4 --shared -a "$app" --yes >/dev/null
  ips=$(fly ips list -a "$app" --json)
  point_domain A "$(jq -r 'first(.[] | select(.Type == "shared_v4")) | .Address' <<< "$ips")"
  point_domain AAAA "$(jq -r 'first(.[] | select(.Type == "v6")) | .Address' <<< "$ips")"
  fly certs add "$DOMAIN" -a "$app" >/dev/null
  until domain_reaches_front_desk; do note "Waiting for $DOMAIN to reach the Front desk..."; sleep 15; done
  printf '  %s✓ %s reaches the Front desk%s\n' "$GREEN" "$DOMAIN" "$RESET"
fi
pause

finish
"$ACCOUNTS_REPO/scripts/accounts" check
}

run_wizard "$@"; exit

