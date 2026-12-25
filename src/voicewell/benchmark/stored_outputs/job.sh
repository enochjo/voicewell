#!/usr/bin/env bash
set -uo pipefail

main() {
  trap finish EXIT
  trap 'echo "The GPU was told to stop."; exit 143' TERM INT HUP
  exec > "$log" 2>&1
  keep_the_log_while_working &
  keeper=$!
  hear_the_clips &
  wait $!
}

hear_the_clips() (
  set -e
  cd "$(mktemp -d)"
  on_the_shelf -o code.tar.gz | tar xz
  bash src/voicewell/gpus/runpod/install.sh --group session --group benchmark
  echo "Installed in $SECONDS s; hearing the Clips."
  timeout "$((HEARING_STOPPED_AT - $(date +%s)))" env PYTHONUNBUFFERED=1 PYTHONPATH=src \
    python3 -c 'from voicewell.benchmark.stored_outputs.on_the_gpu import main; main()'
  echo "Hearing ended, every clip heard kept on the Home shelf, in $SECONDS s in all."
)

keep_the_log_while_working() {
  trap exit TERM
  while true; do
    sleep 60 &
    wait $!
    on_the_shelf "$log" "$RENTAL_LOG" || true
  done
}

finish() {
  local code=$?
  set +u
  echo "The start-up command ended with exit code $code."
  kill "$keeper" 2> /dev/null && wait "$keeper"
  on_the_shelf "$log" "$RENTAL_LOG"
  exit "$code"
}

on_the_shelf() {
  local file=$1 name=$2
  local how=(-T "$file")
  if [[ $file == -o ]]; then how=(-o - --retry-all-errors); fi
  curl -fsS --retry 5 --aws-sigv4 "aws:amz:auto:s3" --user "$TIGRIS_HOME_KEY_ID:$TIGRIS_HOME_SECRET" "${how[@]}" \
    "$RENTAL_FOLDER$name"
}

log=$(mktemp)
main
