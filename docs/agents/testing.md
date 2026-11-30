# Testing

GitHub runs every check and test on each pull request (ADR 73). On the Mac, run only what your change touched:

- While building, run the one test you're working on: `uv run --locked pytest tests/test_<seam>.py -k "<part of its name>"`, or for the Phone page `uv run --locked node_modules/.bin/vitest run -t "<part of its name>"`.
- Before ending a ticket, merge in the latest of the branch you'll merge into, then run `scripts/check --fast` and the test files for what you touched: `tests/test_bench.py` only if you touched the Bench, and the journeys (`uv run --locked python scripts/check_tests.py journeys`) unless `git diff --name-only <that branch>... | scripts/journeys-unaffected` says they can be skipped, as GitHub does (ADR 74).
- Never run `scripts/check` without `--fast` on the Mac. The Mac is shared, and GitHub runs it.

While a spec is built, the parent agent pushes the integration branch after merging each ticket, and merges the next only once `gh pr checks <pull request>` is green.
