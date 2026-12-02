# Testing

While the owner has the Full checks switched on, GitHub runs every check and test on each pull request (ADR 151). On the Mac, run only what your change touched:

- While building, run the one test you're working on: `uv run --locked pytest tests/test_<seam>.py -k "<part of its name>"`, or for the Phone page `uv run --locked node_modules/.bin/vitest run -t "<part of its name>"`.
- Before ending a ticket, merge in the latest of the branch you'll merge into, then run `scripts/check --fast` and the test files for what you touched: `tests/test_bench.py` only if you touched the Bench, and `tests/test_tooling.py` if you touched `scripts/what-changed`, `scripts/merge` or the check runs' time limits.
- Never run `scripts/check` without `--fast` on the Mac. The Mac is shared, and GitHub runs it.

Run the Bench when you judge your change could move what it scores or the GPU money it spends (unless CLAUDE.md says it is paused). When you run it, the pull request shows the Summary of a run on its final code, exactly as printed, under a `## Bench` heading, with your judgment of the trade beneath it. A Quick look's numbers stay out of the pull request. Add `--with-main` when the Summary shows main's newest result is behind in ways that could matter, such as a commit since it that could move a score: the run then plays main's latest commit too and compares with that.

Before merging, run the test files for what you touched and `scripts/check --fast` on the Mac, as for ending a ticket. While the owner has switched the Full checks off on GitHub, nothing else guards main, and `scripts/merge` merges without waiting for them. While a spec is built, the parent agent does the same before merging each ticket into the integration branch, and pushes the integration branch after each.
