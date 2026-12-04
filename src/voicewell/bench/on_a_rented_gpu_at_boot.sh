#!/usr/bin/env bash
# A remake's GPU's start-up command (spec #443, ADR 144): it does the GPU's whole job and then deletes the GPU, however
# the script ends. Its environment is the Mac's (remaking.py) and RunPod's port's (rent_to_run), with RunPod's own.

# 1. First, before anything can fail, a detached timer deletes the GPU once its time is up, whatever happens.
delete_this_gpu() {
  curl -fsS --retry 3 -X DELETE -H "Authorization: Bearer $RUNPOD_API_KEY" "$VOICEWELL_RUNPOD_PODS/$RUNPOD_POD_ID"
}
export -f delete_this_gpu
# shellcheck disable=SC2016 # the timer's own bash reads its time from the environment
setsid nohup bash -c 'sleep "$VOICEWELL_DELETE_AFTER_SECONDS"; delete_this_gpu' > /dev/null 2>&1 < /dev/null &

set -uo pipefail
# Keeps the file $1 as $2 in the remake's folder on the Home shelf; with -o in place of $1, fetches $2 from there.
on_the_shelf() {
  local how=(-T "$1")
  if [[ $1 == -o ]]; then how=(-o - --retry-all-errors); fi
  # Signed as Tigris, the Home shelf's adapter's store, asks: S3's protocol in its one region, "auto".
  curl -fsS --retry 5 --aws-sigv4 "aws:amz:auto:s3" --user "$TIGRIS_HOME_KEY_ID:$TIGRIS_HOME_SECRET" "${how[@]}" \
    "$VOICEWELL_REMAKE_FOLDER$2"
}
# However the script ends, a failure too: its log kept on the Home shelf if it can be, then the GPU deleted. The
# command never ends, as RunPod would start it again; the timer deletes the GPU if nothing else has.
log=$(mktemp)
the_end() {
  local code=$?
  set +u
  echo "The start-up command ended with exit code $code."
  on_the_shelf "$log" gpu.log
  delete_this_gpu
  sleep infinity
}
trap the_end EXIT
# A stop (the timer's delete, or RunPod ending the GPU) is told as one, not as the last command's success.
trap 'echo "The GPU was told to stop."; exit 143' TERM INT HUP
exec > "$log" 2>&1

# 2. A GPU that can't reach its own delete with its own key does no work.
if ! curl -fsS --retry 3 -o /dev/null -H "Authorization: Bearer $RUNPOD_API_KEY" \
  "$VOICEWELL_RUNPOD_PODS/$RUNPOD_POD_ID"; then
  echo "This GPU couldn't reach its own delete through RunPod's API, so it did no work."
  exit 1
fi

# 3. The work: the code, fetched from the remake's folder (the Mac keeps it there just after renting), hears each Test
# clip asked for, keeping each Recorded hearing on the Home shelf as it is heard.
cd "$(mktemp -d)" || exit
on_the_shelf -o code.tar.gz | tar xz || exit
# Waited for in the background, so a stop is heard at once; Python writes its output as it goes, so the log keeps it.
PYTHONUNBUFFERED=1 bash src/voicewell/bench/on_a_rented_gpu.sh &
wait $!
