"""Holds the tests to their shape and size (ADRs 39, 70; CODING_STANDARDS.md, Tests). Run by scripts/check.

Each job sits in its own module, and the test seams and the journeys are listed once, in pyproject.toml's
[tool.voicewell] tables (scripts/seams.py).
`shape` (scripts/shape.py) fails when a test sits anywhere but its seam, or imports past it.
`suite` (scripts/suite.py) runs pytest's seams and then Vitest's, and `journeys` (scripts/journeys.py) the Phone page's
journey tests in Safari's engine and Android's Chrome. Each runs through scripts/timed_runs.py: it fails when a test
fails, and on success prints its time against its Slow line, its slowest tests, and every test's name. A run over its
Slow line still passes, with a warning; only a run still going at its Hang stop is stopped, and fails as stuck (ADR 73).
After a passing run, each saves its time in .check-timings.json, for scripts/slow_line_issue.py (scripts/timings.py).
Each prints what is wrong and exits 1 on a breach; none changes any kept file.
"""

import sys

from journeys import check_journeys
from shape import check_shape
from suite import check_suite

if __name__ == "__main__":
    match sys.argv[1:]:
        case ["shape"]:
            sys.exit(check_shape())
        case ["suite"]:
            sys.exit(check_suite())
        case ["journeys"]:
            sys.exit(check_journeys())
        case _:
            sys.exit("Usage: check_tests.py shape|suite|journeys")
