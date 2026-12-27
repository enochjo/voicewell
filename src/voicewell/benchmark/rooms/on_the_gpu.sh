#!/usr/bin/env bash
set -euo pipefail

main() {
  exec > log 2>&1
  trap hand_everything_in EXIT
  if ! python3 -c 'import ctypes, sys; sys.exit(ctypes.CDLL("libcuda.so.1").cuInit(0) != 0)'; then
    echo "This GPU's CUDA doesn't start."
    hand_in log "$BROKEN_GPU_LINK"
    exit 1
  fi
  until [[ -e over ]]; do sleep 5; hand_in log "$LOG_LINK" || true; done &
  fetched "$CODE_LINK"
  fetched "$GIVEN_LINK"
  bash src/voicewell/gpus/runpod/install.sh --group session --group benchmark --group voices
  echo "Installed in $SECONDS s."
  [[ ! -d given ]] || bench make given/*.txt
  [[ $PLAYS == no ]] || bench play "$ROOMS"/*.json
}

fetched() { curl -fsS --max-time 300 --retry 5 --retry-all-errors "$1" | tar xz; }

hand_in() { curl -fsS --max-time 300 --retry 5 --retry-all-errors -T "$1" "$2"; }

bench() {
  HF_HUB_DISABLE_PROGRESS_BARS=1 PYTHONUNBUFFERED=1 PYTHONPATH=src timeout "$((ENDS_AT - $(date +%s)))" \
    python3 -c 'from voicewell.benchmark.command import main; main()' "$@"
}

hand_everything_in() {
  local code=$?
  echo "Ended with exit code $code after $SECONDS s."
  touch over
  wait
  mkdir -p "$ROOMS"
  tar czf results.tar.gz -C "$ROOMS" .
  hand_in log "$LOG_LINK"
  hand_in results.tar.gz "$RESULTS_LINK"
  sleep "$STAYS_SECONDS"
}

cd "$(mktemp -d)"
main
