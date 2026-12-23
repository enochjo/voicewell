"""Checks that the Tests' own Hang stop ends a stuck run before GitHub's guard on them, or scripts/merge's wait for them,
could. Prints each that could end first, and exits 1 if there is any."""

import re
import sys

from check_runs import HANG_STOP_SECONDS, STOP_GRACE_SECONDS, as_duration
from checkout import ROOT

# What the Tests spend on GitHub besides running the tests: installing (PR #163).
SETUP_SECONDS_ON_GITHUB = 3 * 60


def limit_breaches() -> list[str]:
    """Each place where GitHub's guard on the Tests, or scripts/merge's wait for a running check, could end before a
    stuck run of the Tests reaches its Hang stop."""
    workflow = (ROOT / ".github/workflows/tests.yml").read_text()
    guard_minutes = int(must_find(r"^\s*timeout-minutes:\s*(\d+)\s*$", workflow, "tests.yml's timeout-minutes"))
    merge_wait = int(must_find(r"\brun_wait=(\d+)\b", (ROOT / "scripts/merge").read_text(), "scripts/merge's run_wait"))
    longest = SETUP_SECONDS_ON_GITHUB + HANG_STOP_SECONDS + STOP_GRACE_SECONDS
    breaches = []
    if guard_minutes * 60 < longest:
        breaches.append(
            f".github/workflows/tests.yml's timeout-minutes of {guard_minutes} could stop the Tests "
            f"before a stuck run reaches its Hang stop: the setup and the Tests' Hang stop and grace take up to "
            f"{as_duration(longest)} (scripts/running_tests/check_runs.py)"
        )
    if merge_wait < guard_minutes * 60:
        breaches.append(
            f"scripts/merge's run_wait of {as_duration(merge_wait)} ends before the Tests' guard of "
            f"{guard_minutes} min (.github/workflows/tests.yml), so it could refuse a run that is still allowed"
        )
    return breaches


def must_find(pattern: str, text: str, what: str) -> str:
    """The one value the pattern finds in the text; a value missing, or written twice, stops the check naming it."""
    found = re.findall(pattern, text, re.MULTILINE)
    if len(found) != 1:
        sys.exit(f"Can't read {what}: found {len(found)} values where one is written.")
    return str(found[0])


if __name__ == "__main__":
    breaches = limit_breaches()
    for breach in breaches:
        print(breach)
    sys.exit(1 if breaches else 0)
