# Sourced first by every entry command, from the checkout's root, again doing nothing: it then runs match_lock_files, and
# needs for each tool outside the lock files. It writes the command's record to voicewell-entry-commands.tsv in the git
# directory as the command ends, when a command that waited for the Mac says so last, naming whom for.
# shellcheck shell=bash

[[ -z ${entry_started:-} ]] || return 0

entry_now() { perl -MTime::HiRes=time -e 'printf "%.2f", time'; }

entry_started=$(entry_now) entry_started_at=$(date +%FT%T%z) entry_setup=0 entry_setup_since="" entry_outcome=""
entry_command="$(cd "$(dirname "$0")" && pwd -P)/$(basename "$0")"
entry_command="${entry_command#"$(pwd -P)/"}${*:+ $*}"
# The git directory every worktree shares.
entry_shared="$(git rev-parse --path-format=absolute --git-common-dir)"
# The tree the command runs on, as what it makes, such as the Drawing's index, names it.
VOICEWELL_TREE="$(git rev-parse 'HEAD^{tree}')"
[[ -z "$(git status --porcelain)" ]] || VOICEWELL_TREE+=" with uncommitted changes"
export VOICEWELL_TREE
# A run waiting for the Mac adds a line to this file: its seconds, a tab, and whom it waited for. A command started by
# another in the same checkout adds its waits to its parent's, which says them.
entry_waits_above=""
[[ ${VOICEWELL_WAITS_IN:-} != "$(pwd -P)" ]] || entry_waits_above=${VOICEWELL_WAITS:-}
VOICEWELL_WAITS=$(mktemp) VOICEWELL_WAITS_IN=$(pwd -P)
export VOICEWELL_WAITS VOICEWELL_WAITS_IN
entry_finishers=()
trap 'entry_ends $?' EXIT

# Has the command, as it ends, run `finisher` with its exit status, before its record is written and its waits said.
entry_finally() { entry_finishers+=("$1"); }

# Ends the command at once, its record saying it ended so: as a pass already recorded for its tree.
entry_succeeds_as() {
  entry_outcome=$1
  exit 0
}

entry_ends() {
  local status=$1 finisher waited outcome log
  for finisher in ${entry_finishers[@]+"${entry_finishers[@]}"}; do "$finisher" "$status"; done
  [[ -z $entry_setup_since ]] || entry_setup_ends
  waited=$(awk -F '\t' '{ s += $1 } END { printf "%.2f", s }' "$VOICEWELL_WAITS")
  if [[ -n $entry_waits_above ]]; then cat "$VOICEWELL_WAITS" >>"$entry_waits_above"; else cut -f 2 "$VOICEWELL_WAITS"; fi
  rm -f "$VOICEWELL_WAITS"
  outcome="failed (exit $status)"
  ((status != 0)) || outcome=${entry_outcome:-succeeded}
  log="$entry_shared/voicewell-entry-commands.tsv"
  # Only one of several commands ending at once creates the file and writes its header.
  (set -o noclobber && printf 'started\tcommand\tcheckout\ttree\tsetup s\twait s\trun s\toutcome\n' >"$log") 2>/dev/null || :
  # One short line is one write, so records from commands ending at once don't interleave.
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

# Brings this checkout's installed libraries to the lock files, as uv run --locked does for Python's, installing only
# what differs. It ends the command, saying why, at a node_modules linked from elsewhere, or with no uv.
match_lock_files() {
  local checkout
  entry_setup_begins
  checkout=$(pwd -P)
  may_install

  # A command started by another in this checkout finds the libraries already matched.
  if [[ ${VOICEWELL_LIBRARIES_MATCHED:-} != "$checkout" ]]; then
    uv sync --locked --quiet \
      || entry_refuses "Python's libraries can't be installed from uv.lock; if it needs updating, run uv lock."
    # npm keeps a copy of the lock file's entries for what it installed, leaving out optional ones not for this machine.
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

# Ends the command, saying why, at a node_modules linked from elsewhere, or with no uv, before anything is installed.
may_install() {
  if [[ -L node_modules ]]; then
    entry_refuses "node_modules is a link to $(readlink node_modules), and every checkout owns its own libraries:
installing through the link would replace the other checkout's. Remove the link (rm node_modules) and run this again;
it installs this checkout's own in seconds."
  fi
  command -v uv >/dev/null 2>&1 || entry_misses uv
}

# Ends the command, naming scripts/set-up, when this tool outside the lock files is missing: webkit or gh.
needs() {
  entry_setup_begins
  case $1 in
    webkit)
      uv run --locked node -e \
        'process.exit(require("fs").existsSync(require("playwright").webkit.executablePath()) ? 0 : 1)' \
        || entry_misses WebKit
      ;;
    gh) command -v gh >/dev/null 2>&1 || entry_misses "gh, GitHub's command line," ;;
    *) entry_refuses "needs knows no tool $1." ;;
  esac
  entry_setup_ends
}

entry_refuses() {
  printf '%s\n' "$1" >&2
  exit 1
}

entry_misses() {
  entry_refuses "$1 is missing: run scripts/set-up, which installs it, then run this again."
}
