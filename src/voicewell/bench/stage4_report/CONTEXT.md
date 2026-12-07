# Stage 4: the Report

No command of its own; stage 3's run hands it the scores.

- **Reads:** stage 3's scores, in memory.
- **Does:** lays them out: the Results file, and a summary in plain English.
- **Writes:** one Report folder per run in the Mac's Bench folder, `$MAC_BENCH_FOLDER/runs/<date-time>-<branch>/`, holding `results.json` (the Results file) and `summary.md` (the summary, also printed). Two runs are compared by reading their two Results files (ADR 144).
- **Check:** the Bench run tests in `tests/test_bench.py` read the Results file and summary each run leaves.
