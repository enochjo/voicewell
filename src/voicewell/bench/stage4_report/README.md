# Stage 4: the Report

No command of its own; stage 3's run writes it.

- **Reads:** stage 3's scores.
- **Does:** lays them out: the Results file, and a summary in plain English.
- **Writes:** a Report folder per run in the Bench folder on the Mac (`runs/`). Two runs are compared by reading their two Results files (ADR 144).
- **Checked by:** the Bench run tests in `tests/test_bench.py` read the Results file and summary each run leaves.
