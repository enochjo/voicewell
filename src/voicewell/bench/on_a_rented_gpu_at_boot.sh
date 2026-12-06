#!/usr/bin/env bash
# A remake's GPU's start-up command (spec #443, ADR 144): does the GPU's whole job, then deletes the GPU, however
# the script ends.

# Keeps the file $1 as $2 in the remake's folder on the Home shelf; with -o in place of $1, fetches $2.
on_the_shelf() {
  local how=(-T "$1")
  if [[ $1 == -o ]]; then how=(-o - --retry-all-errors); fi
  # Tigris's one region is "auto".
  curl -fsS --retry 5 --aws-sigv4 "aws:amz:auto:s3" --user "$TIGRIS_HOME_KEY_ID:$TIGRIS_HOME_SECRET" "${how[@]}" \
    "$VOICEWELL_REMAKE_FOLDER$2"
}
# The GPU's log, kept on the Home shelf as gpu.log.
log=$(mktemp)
# Tries about once a minute, however long RunPod's API is down, until RunPod confirms or answers 404.
delete_this_gpu() {
  local answer
  until answer=$(curl -sS -o /dev/null -w '%{http_code}' -X DELETE -H "Authorization: Bearer $RUNPOD_API_KEY" \
    "$VOICEWELL_RUNPOD_PODS/$RUNPOD_POD_ID") && [[ $answer == 2?? || $answer == 404 ]]; do
    echo "Deleting this GPU failed: RunPod answered ${answer:-nothing}. Trying again in a minute." >> "$log"
    on_the_shelf "$log" gpu.log
    sleep 60
  done
}
export -f on_the_shelf delete_this_gpu
export log

# 1. Before anything can fail, a detached timer deletes the GPU once its time is up.
# shellcheck disable=SC2016 # the timer's own bash reads its time from the environment
setsid nohup bash -c 'sleep "$VOICEWELL_DELETE_AFTER_SECONDS"; delete_this_gpu' > /dev/null 2>&1 < /dev/null &

set -uo pipefail
# The command never ends, as RunPod would start it again; the timer deletes the GPU if nothing else has.
the_end() {
  local code=$?
  set +u
  echo "The start-up command ended with exit code $code."
  on_the_shelf "$log" gpu.log
  delete_this_gpu
  sleep infinity
}
trap the_end EXIT
trap 'echo "The GPU was told to stop."; exit 143' TERM INT HUP
# Appended to, as the timer's failed deletes write to the same log.
# Appended to, as the timer's failed deletes are written to the same log.
exec >> "$log" 2>&1

# 2. A GPU that can't reach its own delete with its own key does no work.
if ! curl -fsS --retry 3 -o /dev/null -H "Authorization: Bearer $RUNPOD_API_KEY" \
  "$VOICEWELL_RUNPOD_PODS/$RUNPOD_POD_ID"; then
  echo "This GPU couldn't reach its own delete through RunPod's API, so it did no work."
  exit 1
fi

# 3. The work, on the code the Mac kept in the remake's folder just after renting.
cd "$(mktemp -d)" || exit
on_the_shelf -o code.tar.gz | tar xz || exit
# Waited for in the background, so a stop is heard at once.
PYTHONUNBUFFERED=1 bash src/voicewell/bench/on_a_rented_gpu.sh &
wait $!
