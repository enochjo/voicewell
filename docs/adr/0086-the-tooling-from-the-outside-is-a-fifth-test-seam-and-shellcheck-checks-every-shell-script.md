# 86. The tooling, from the outside, is a fifth test seam, and shellcheck checks every shell script

**Status:** Today's approach, open to change by a new ADR (ADR 61). It amends ADR 39, approved by the owner on spec #337: its four seams (ADR 70 added the fourth) become five. ADR 39's other rules stand.

Tests may enter at a fifth seam, the tooling from the outside, beside a session, the Front desk and the Bench from the outside and the Phone page's pure piece. Its programs are the scripts that decide which checks run and whether code reaches main: `scripts/what-changed` (ADR 82), `scripts/merge` (ADR 73), and the time limits `scripts/check_runs.py limits` holds. A test runs a script as its callers do, as a command on a scratch copy of the repository, and reads what a caller would: the word printed, the exit code and what it said, and the state GitHub's fake is left in. Like the other seams, it has one test file, `tests/test_tooling.py`, listed in the seam table in `pyproject.toml`, and its test imports nothing from Voicewell.

- `what-changed` runs in a scratch git repository holding it and what it reads; each test commits a set of changed files and checks the word it prints, one test per word: `documents`, `bench` and `other`.
- `merge` runs in a scratch folder with GitHub's one fake, a fake `gh` first on its path, which answers the calls `merge` makes from a pull request kept in a file and reads each answer with `--jq` as gh does, using the jq library from the lock files. The clock is faked too, by a `sleep` that returns at once and adds up what it was asked to wait. Tests cover a green merge, a red check, no check starting, a branch behind main brought up to date (and a conflict doing so), and a draft or a pull request not open.
- The time limits are checked by running `check_runs.py limits` on a scratch copy whose GitHub guard, or merge wait, is written too short.

The fakes of `gh` and `sleep` are written into the scratch folder by the test file itself, so they are kept in the seam file, as ADR 39 keeps every fake used only by tests. The fake `gh` refuses any call it doesn't know, so a new call in `merge` fails a test rather than passing quietly.

shellcheck runs in the Fast checks on every shell script the repository keeps, named `.sh` or with a first line that runs bash or sh, installed from the lock files as shellcheck-py. A finding is fixed, or silenced on its line with a mark that names the rule and says why, as for the other linters.

We chose this because `what-changed` decides whether GitHub skips the checks and `merge` decides whether code reaches main, so one wrong rule in either could silently skip every check or merge red code, and ADR 39's four seams forbade testing them. The scripts already carried shellcheck marks, but nothing ran shellcheck.

## Considered options

- **No tests of the tooling, as before.** Rejected by the owner. They are the riskiest untested code in the repository.
- **Rewriting the scripts in Python, to test their insides.** Rejected. Their callers, the push gate and GitHub's workflows, run them as commands before any library is installed, and ADR 39 tests through a program's outer edge, not its insides.
- **A fake `gh` that prints each answer already filtered.** Rejected. The `--jq` filters in `merge`, which decide green from red, would go untested.
- **Settings in `merge` to shorten its waits for tests.** Rejected. A fake `sleep` fakes the clock as the stepped clock does elsewhere, and leaves `merge` as it runs.

## Consequences

- One more test file, kept under the suite's Slow line, which is not raised for it.
- Some of `merge`'s promises are not tested, left for the owner to weigh against the Slow line: refusing after an hour of checks still running (with every call to the fake `gh` a new program, the 240 asks of that hour take about 20 seconds); waiting again when main moves during the wait; starting over when someone pushes to the branch during the wait; and refusing when GitHub stops answering, when it doesn't show the updated branch within a minute, when it won't merge, or when the pull request can't be read.
- The push gate, `scripts/git-hooks/pre-push`, is not tested through this seam; it is checked by shellcheck only.
