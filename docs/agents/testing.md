# Testing

While the owner has the Full checks switched on, GitHub runs every check and test on each pull request (ADR 151). On the Mac, run only what your change touched:

- While building, run the one test you're working on: `uv run --locked pytest tests/test_<seam>.py -k "<part of its name>"`, or for the Phone page `uv run --locked node_modules/.bin/vitest run -t "<part of its name>"`.
- Before ending a ticket, merge in the latest of the branch you'll merge into, then run `scripts/check --fast` and the test files for what you touched: `tests/test_bench.py` only if you touched the Bench, and `tests/test_tooling.py` if you touched `scripts/what-changed`, `scripts/merge` or the suite's time limits.
- Never run `scripts/check` without `--fast` on the Mac. The Mac is shared, and GitHub runs it.

Run the Bench when you judge your change could move what it scores or the GPU money it spends. Before you try such a change, read `scripts/bench --help`.

Before merging, run the test files for what you touched and `scripts/check --fast` on the Mac, as for ending a ticket. While a spec is built, do the same before merging each ticket into the integration branch, and push it after each.
