# Scoring: the Bench run

On the Mac, free, a few minutes: `scripts/bench` (a Quick look) or `scripts/bench --translate`. Its command is `run.py`:
`main` reads the settings and plugs in the Home shelf and, with `--translate`, Claude; `bench_run(...)` is the whole run
with those handed in, which tests call.

- **Reads:** the Test clip set and its Recorded hearings from the Home shelf; with `--translate`, live translations.
- **Does:** replays the first 3 clips of each Scenario through this checkout's code, then scores each against its Answer key (wrong words by tcpWER, delay, steadiness, cost). Stops, naming `scripts/bench remake-hearings`, if a hearing is missing.
- **Writes:** nothing of its own; `bench_run` hands the scores straight to the Report, in memory.
- **Check:** `tests/test_bench.py`, `TestABenchRun`, `TestNamingVoices`, `TestCorrections`, `TestATranslatedRun`, `TestTranslationCloseness`; and a Quick look's Results file compared before and after a change.
