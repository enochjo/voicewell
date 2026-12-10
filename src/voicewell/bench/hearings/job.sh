#!/usr/bin/env bash
# What the rented GPU runs (ADR 155); the job's settings are in job.py.
set -uo pipefail

main() {
  start_the_delete_timer                                          # 1.
  trap finish EXIT                                                # from here, a failure or a stop jumps to step 3
  trap 'echo "The GPU was told to stop."; exit 143' TERM INT HUP
  exec >> "$log" 2>&1                                             # appended to, as the timer writes there too
  keep_the_log_while_working &
  keeper=$!
  hear_the_clips &                                                # 2. in the background, so a stop is heard at once
  wait $!
  finish                                                          # 3.
}

# 1. Deletes the GPU once job.py's TIME is up, whatever happens to the rest: RunPod has no time limit of its own.
start_the_delete_timer() {
  # shellcheck disable=SC2016 # the timer's own bash reads its time from the environment
  setsid nohup bash -c 'sleep "$VOICEWELL_DELETE_AFTER_SECONDS"; delete_this_gpu' > /dev/null 2>&1 < /dev/null &
}

# 2. Fetches the code, installs it, and hears the clips. Runs in its own process and stops at its first error, so an
# error never skips step 3.
hear_the_clips() (
  set -e
  cd "$(mktemp -d)"
  on_the_shelf -o code.tar.gz | tar xz
  local uv_version=0.13.10 # pinned, so a new uv release can't change how a GPU installs
  curl -LsSf "https://astral.sh/uv/$uv_version/install.sh" | sh > /dev/null
  export PATH="$HOME/.local/bin:$PATH"
  # The Bench's command module reaches every adapter, so the Front desk's group comes too. --no-deps: the export
  # already pins every library, and resolving again would ask chime-utils for tools the lock file leaves out.
  uv export --locked --quiet --no-default-groups --group session --group torch-cuda --group bench --group front-desk \
    --no-hashes --no-emit-project -o requirements.txt
  uv pip install --system --break-system-packages --python "$(command -v python3)" --index-strategy unsafe-best-match \
    --extra-index-url https://download.pytorch.org/whl/cu128 --no-deps -r requirements.txt
  echo "Installed in $SECONDS s; hearing the Test clips."
  PYTHONUNBUFFERED=1 PYTHONPATH=src python3 -c 'from voicewell.bench.hearings.hear import main; main()'
  echo "Every Test clip asked for is heard and kept on the Home shelf, in $SECONDS s in all."
)

# Keeps the log on the Home shelf about once a minute while the work runs, so a GPU that dies hard leaves it up to its
# last upload. A failed upload is ignored. Told to stop, it first finishes an upload under way, so none lands after
# step 3's.
keep_the_log_while_working() {
  trap exit TERM
  while true; do
    sleep 60 &
    wait $! # rather than sleep in the foreground, so being told to stop is heard at once
    on_the_shelf "$log" gpu.log || true
  done
}

# 3. Saves the log and deletes the GPU. Never ends, as RunPod would start the script again.
finish() {
  local code=$?
  set +u
  echo "The start-up command ended with exit code $code."
  kill "$keeper" 2> /dev/null && wait "$keeper"
  on_the_shelf "$log" gpu.log
  delete_this_gpu
  exec sleep infinity # in place of this script, so nothing runs step 3 again once the GPU is deleted
}

# ── Helpers ──────────────────────────────────────────────────────────────────────────────────────────────────────────

# Keeps the file `file` as `name` in the remake's folder on the Home shelf; with -o as `file`, fetches `name`.
on_the_shelf() {
  local file=$1 name=$2
  local how=(-T "$file")
  if [[ $file == -o ]]; then how=(-o - --retry-all-errors); fi
  # Tigris's one region is "auto".
  curl -fsS --retry 5 --aws-sigv4 "aws:amz:auto:s3" --user "$TIGRIS_HOME_KEY_ID:$TIGRIS_HOME_SECRET" "${how[@]}" \
    "$VOICEWELL_REMAKE_FOLDER$name"
}

# Tries about once a minute, however long RunPod's API is down, until RunPod confirms or answers 404: a delete that is
# never retried leaves the GPU billing. Calls RunPod directly: the app's code may not be installed yet.
delete_this_gpu() {
  local answer
  until answer=$(curl -sS -o /dev/null -w '%{http_code}' -X DELETE -H "Authorization: Bearer $RUNPOD_API_KEY" \
    "$VOICEWELL_RUNPOD_PODS/$RUNPOD_POD_ID") && [[ $answer == 2?? || $answer == 404 ]]; do
    echo "Deleting this GPU failed: RunPod answered ${answer:-nothing}. Trying again in a minute." >> "$log"
    on_the_shelf "$log" gpu.log
    sleep 60
  done
}

log=$(mktemp) # the GPU's log, kept on the Home shelf as gpu.log
# The timer runs in a bash of its own, so it needs these handed down.
export -f on_the_shelf delete_this_gpu
export log
main
