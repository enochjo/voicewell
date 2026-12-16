#!/usr/bin/env bash
# What the rented GPU runs; the GPU is deleted when it ends. Its timings and retry counts are guessed, not measured.
set -uo pipefail

main() {
  trap finish EXIT                                                # however the script ends, it reaches step 2
  trap 'echo "The GPU was told to stop."; exit 143' TERM INT HUP
  exec > "$log" 2>&1
  keep_the_log_while_working &
  keeper=$!
  hear_the_clips &                                                # 1. in the background, so a stop is heard at once
  wait $!
}                                                                 # 2. finish, as the script ends

# 1. Fetches the code, installs it, and hears the clips. Runs in its own process and stops at its first error, so an
# error never skips step 2.
hear_the_clips() (
  set -e
  cd "$(mktemp -d)"
  on_the_shelf -o code.tar.gz | tar xz
  # The Benchmark's command module reaches every adapter, so the Front desk's group comes too.
  bash src/voicewell/renting/install_on_a_gpu.sh --group session --group torch-cuda --group benchmark --group front-desk
  echo "Installed in $SECONDS s; hearing the Clips."
  # Hearing stops starting clips in time by itself; should one hang, it is stopped at VOICEWELL_HEARING_ENDS_BY all the
  # same, so the script ends, and RunPod deletes the GPU, before RunPod's 2-hour stop would leave it only stopped.
  timeout "$((VOICEWELL_HEARING_ENDS_BY - $(date +%s)))" env PYTHONUNBUFFERED=1 PYTHONPATH=src \
    python3 -c 'from voicewell.benchmark.making_stored_model_outputs.gpu_start import main; main()'
  echo "Hearing ended, every clip heard kept on the Home shelf, in $SECONDS s in all."
)

# Uploads the log about once a minute, so a GPU that dies hard still leaves its log up to then. A stop waits for an
# upload under way, so none lands after the final one.
keep_the_log_while_working() {
  trap exit TERM
  while true; do
    sleep 60 &
    wait $! # rather than sleep in the foreground, so being told to stop is heard at once
    on_the_shelf "$log" "$VOICEWELL_HEARING_LOG" || true
  done
}

# 2. Saves the log, and ends the script with the work's exit code, so RunPod deletes the GPU.
finish() {
  local code=$?
  set +u
  echo "The start-up command ended with exit code $code."
  kill "$keeper" 2> /dev/null && wait "$keeper"
  on_the_shelf "$log" "$VOICEWELL_HEARING_LOG"
  exit "$code"
}

# ── Helpers ──────────────────────────────────────────────────────────────────────────────────────────────────────────

# Keeps the file `file` as `name` in the rental's folder on the Home shelf; with -o as `file`, fetches `name`.
on_the_shelf() {
  local file=$1 name=$2
  local how=(-T "$file")
  if [[ $file == -o ]]; then how=(-o - --retry-all-errors); fi
  # Tigris's one region is "auto".
  curl -fsS --retry 5 --aws-sigv4 "aws:amz:auto:s3" --user "$TIGRIS_HOME_KEY_ID:$TIGRIS_HOME_SECRET" "${how[@]}" \
    "$VOICEWELL_HEARING_FOLDER$name"
}

log=$(mktemp) # the GPU's log, kept on the Home shelf as VOICEWELL_HEARING_LOG names it
main
