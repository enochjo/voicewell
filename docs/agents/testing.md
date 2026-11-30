# Testing

How agents run tests and checks. The reasons are in ADR 73 (where the checks run, the Slow line and the Hang stop) and ADR 39 (which tests are kept, and where).

The **Fast checks** (`scripts/check --fast`) take seconds and run no tests. The **Full checks** (`scripts/check`) add the tests and the journeys, and take minutes. See `GLOSSARY.md`.

## While building

Run only the test you are working on. Every command below runs from the repository's root.

One Python test, by its name or part of it:

```sh
uv run --locked pytest tests/test_session.py -k "hosts_phone_is_told_the_invite"
```

or by its full place, file, class and test:

```sh
uv run --locked pytest "tests/test_session.py::TestJoining::test_the_hosts_phone_is_told_the_invite_and_a_guests_phone_that_arrives_with_it_is_let_in"
```

One Phone page test, by its name or part of it:

```sh
uv run --locked node_modules/.bin/vitest run -t "the page shows the session is ready when it is told so"
```

Format, lint and types may run any time; they are quick:

```sh
uv run --locked ruff format --check && uv run --locked ruff check && uv run --locked mypy
uv run --locked node_modules/.bin/biome ci . && uv run --locked node_modules/.bin/tsc
```

The Bench's tests (`tests/test_bench.py`) take most of the suite's time: on the Mac, 79 s of 94 s (measured for spec #156); on GitHub, 150 s of 176 s (#159, PR #176). Run them only when your change touches the Bench.

## Ending a ticket

1. Bring in the latest work: merge the tip of the integration branch (or of main, outside a spec) into your branch.
2. Run the Fast checks: `scripts/check --fast`.
3. Run the tests for what your ticket touched: the seam file or files it reaches (`uv run --locked pytest tests/test_<seam>.py`), the Phone page's (`uv run --locked node_modules/.bin/vitest run`), and, when the Phone page changed, the journeys (`uv run --locked python scripts/check_tests.py journeys`).

Never run the Full checks on the Mac. GitHub runs them on your pull request.

## A slow run

If a run is slow, or GitHub warns that the tests are over their Slow line, report the time and go on. Never re-run a test, edit it, merge it into another or delete it for speed. Only the owner decides whether to trim the tests or raise a Slow line, from the issue "The tests are over their Slow line". A parent agent passes the times its ticket agents report on to the owner.

A run still going at its Hang stop (10 minutes) is stopped and fails as stuck. That is a failure to fix, not a slowness to report.

## While a spec is built

After merging each ticket into the integration branch, the parent agent pushes the integration branch. GitHub then runs the Full checks on its draft pull request. Before merging the next ticket, the parent checks the latest result (`gh pr checks <pull request>`). While it is red, the parent stops merging until a fix is in.

## Merging to main

Agents merge to main only with `scripts/merge <pull request>`. It brings the branch up to date with main, waits for GitHub's checks, refuses a red result and merges a green one. See `scripts/merge --help`. Never merge to main any other way, and never push to main.
