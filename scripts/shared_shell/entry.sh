#!/usr/bin/env bash
entry_now() { perl -MTime::HiRes=time -e 'printf "%.2f", time'; }

entry_started=$(entry_now) entry_started_at=$(date +%FT%T%z) entry_setup=0 entry_setup_since=""
entry_command="$(cd "$(dirname "$0")" && pwd -P)/$(basename "$0")"
entry_command="${entry_command#"$(pwd -P)/"}${*:+ $*}"
entry_shared="$(git rev-parse --path-format=absolute --git-common-dir)"
VOICEWELL_TREE="$(git rev-parse 'HEAD^{tree}')"
[[ -z "$(git status --porcelain)" ]] || VOICEWELL_TREE+=" with uncommitted changes"
VOICEWELL_WAITS=$(mktemp)
export VOICEWELL_WAITS
trap 'entry_ends $?' EXIT

entry_ends() {
  local status=$1 waited outcome log
  [[ -z $entry_setup_since ]] || entry_setup_ends
  waited=$(awk -F '\t' '{ s += $1 } END { printf "%.2f", s }' "$VOICEWELL_WAITS")
  cut -f 2 "$VOICEWELL_WAITS"
  rm -f "$VOICEWELL_WAITS"
  outcome="failed (exit $status)"
  ((status != 0)) || outcome=succeeded
  ((status != 2)) || outcome="couldn't run (exit 2)"
  log="$entry_shared/voicewell-entry-commands.tsv"
  (set -o noclobber && printf 'started\tcommand\tcheckout\ttree\tsetup s\twait s\trun s\toutcome\n' >"$log") 2>/dev/null || :
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$entry_started_at" "$entry_command" "$(pwd -P)" \
    "$VOICEWELL_TREE" "$entry_setup" "$waited" \
    "$(awk -v s="$entry_started" -v e="$(entry_now)" -v u="$entry_setup" -v w="$waited" 'BEGIN { printf "%.2f", e - s - u - w }')" \
    "$outcome" >>"$log"
  exit "$status"
}

entry_setup_begins() { entry_setup_since=$(entry_now); }

entry_setup_ends() {
  entry_setup=$(awk -v t="$entry_setup" -v s="$entry_setup_since" -v e="$(entry_now)" 'BEGIN { printf "%.2f", t + e - s }')
  entry_setup_since=""
}

match_lock_files() {
  local checkout
  entry_setup_begins
  checkout=$(pwd -P)
  may_install

  if [[ ${VOICEWELL_LIBRARIES_MATCHED:-} != "$checkout" ]]; then
    uv sync --locked --quiet \
      || entry_refuses "Python's libraries can't be installed from uv.lock; if it needs updating, run uv lock."
    if ! uv run --locked python -c '
import json, sys
wanted = json.load(open("package-lock.json"))["packages"]
installed = json.load(open("node_modules/.package-lock.json"))["packages"]
sys.exit(any(wanted.get(path) != entry for path, entry in installed.items())
         or any(path and path not in installed and not entry.get("optional") for path, entry in wanted.items()))
' 2>/dev/null; then
      uv run --locked npm ci --prefer-offline --no-audit --no-fund --loglevel=error >&2 \
        || entry_refuses "The Phone page's libraries can't be installed from package-lock.json; if it differs from
package.json, run uv run npm install."
    fi
    export VOICEWELL_LIBRARIES_MATCHED=$checkout
  fi
  entry_setup_ends
}

may_install() {
  if [[ -L node_modules ]]; then
    entry_refuses "node_modules is a link to $(readlink node_modules), and every checkout owns its own libraries:
installing through the link would replace the other checkout's. Remove the link (rm node_modules) and run this again;
it installs this checkout's own in seconds."
  fi
  PATH+=":$HOME/.local/bin"
  command -v uv >/dev/null 2>&1 || entry_misses uv "curl -LsSf https://astral.sh/uv/install.sh | sh"
}

entry_refuses() {
  printf '%s\n' "$1" >&2
  exit 2
}

entry_misses() {
  entry_refuses "$1 is missing. Install it, then run this again:
  $2"
}

hooks_are_on() { [[ $(git config core.hooksPath) == *scripts/git-hooks ]]; }

switch_hooks_on() {
  local said
  hooks_are_on || said=$(git config core.hooksPath scripts/git-hooks 2>&1) || { sleep 1; hooks_are_on; } \
    || entry_refuses "The Git hooks can't be switched on: $said"
}

switch_hooks_on
