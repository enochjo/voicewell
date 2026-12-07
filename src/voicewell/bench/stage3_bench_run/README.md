# Stage 3: the Bench run

On the Mac, free, a few minutes: `scripts/bench`.

- **Reads:** the Test clip set and its Recorded hearings; with `--translate`, live translations.
- **Does:** replays the first 3 clips of each Scenario through this checkout's code, then scores each against its Answer key (wrong words by tcpWER, delay, steadiness, cost). Stops, naming stage 2's command, if a hearing is missing.
- **Writes:** the scores, which `../start_up.py` hands to stage 4.
- **Checked by:** `tests/test_bench.py`, `TestABenchRun`, `TestNamingVoices`, `TestCorrections`, `TestATranslatedRun`, `TestTranslationCloseness`.
