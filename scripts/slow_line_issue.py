"""Tells the owner, in one issue, when a GitHub run of the Full checks went over a Slow line (ADR 73).

Run by the Full checks' workflow (.github/workflows/full-checks.yml) after scripts/check, never by scripts/check
itself, so a run on the Mac only prints its warning and opens nothing; run anywhere but GitHub, this refuses.
It reads the times this run saved (scripts/check_tests.py keeps a run over its line like any other). For the suite or
the journeys over their Slow line, it writes the warning to the run's summary on the pull request's check page, and opens
the issue titled ISSUE_TITLE, labelled needs-triage, or comments on it if it is already open. Either says which run,
which pull request, the time against the line, and the 5 slowest tests or journeys.
A run under both lines opens and comments on nothing.
Going over a line never fails the run; the issue says who acts on it, and how (check_tests.OVER_THE_LINE_ADVICE).
It exits 1 only when it couldn't tell the owner, and 2 when run off GitHub.
Two runs crossing at the same moment can each open an issue; the owner closes one.
"""

import json
import os
import subprocess
import sys

from check_tests import OVER_THE_LINE_ADVICE, TimedRun, as_duration, saved_crossings

ISSUE_TITLE = "The tests are over their Slow line"
ISSUE_LABEL = "needs-triage"
ABOUT_THE_ISSUE = (
    "A GitHub run of the Full checks went over a Slow line. Going over a Slow line warns; it never fails a run.\n\n"
    f"{OVER_THE_LINE_ADVICE} Each later run over a line adds a comment here while this issue is open.\n\n"
)


def as_markdown(crossing: TimedRun) -> str:
    """A run over its Slow line, as the owner reads it: its time against the line, and its slowest."""
    lines = [f"**{crossing.time_against_line()}**.", "", f"The {len(crossing.slowest)} slowest:", ""]
    lines += [f"- {as_duration(timed.seconds)}  {timed.name}" for timed in crossing.slowest]
    return "\n".join(lines)


def gh(*arguments: str, stdin: str | None = None) -> str:
    """What the GitHub command line printed, run against this repository with the run's own token."""
    return subprocess.run(["gh", *arguments], input=stdin, capture_output=True, text=True, check=True).stdout


def tell_the_owner(report: str) -> str:
    """Comments on the open Slow-line issue, or opens it when none is open, and gives the comment's or issue's link."""
    # Listed rather than searched: GitHub's search can miss an issue opened moments before.
    listed = json.loads(gh("issue", "list", "--state", "open", "--limit", "1000", "--json", "number,title"))
    open_issues = sorted(issue["number"] for issue in listed if issue["title"] == ISSUE_TITLE)
    if open_issues:
        return gh("issue", "comment", str(open_issues[0]), "--body-file", "-", stdin=report).strip()
    body = ABOUT_THE_ISSUE + report
    return gh("issue", "create", "--title", ISSUE_TITLE, "--label", ISSUE_LABEL, "--body-file", "-", stdin=body).strip()


def main() -> int:
    """Tells the owner of this run's crossings, if any: 0 when told or nothing to tell, 1 when telling failed."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        print("Only the Full checks' run on GitHub tells the owner; on the Mac, scripts/check prints the warning.")
        return 2
    # Read first, so a workflow that doesn't pass one fails on every run, not only the first slow one.
    environment = os.environ
    run_link = (
        f"{environment['GITHUB_SERVER_URL']}/{environment['GITHUB_REPOSITORY']}/actions/runs/"
        f"{environment['GITHUB_RUN_ID']}/attempts/{environment['GITHUB_RUN_ATTEMPT']}"
    )
    pull_request, commit, summary_file = (
        environment["PULL_REQUEST"],
        environment["COMMIT"],
        environment["GITHUB_STEP_SUMMARY"],
    )
    crossings = saved_crossings()
    if not crossings:
        print("Under both Slow lines, or no passing run of the tests: nothing to tell the owner.")
        return 0
    report = (
        f"Run: {run_link}\nPull request: #{pull_request}, at {commit}\n\n"
        + "\n\n".join(as_markdown(crossing) for crossing in crossings)
        + "\n"
    )
    # On the pull request's check page: the run's summary, and a warning beside the check.
    with open(summary_file, "a") as summary:
        summary.write(
            f"## ⚠️ {ISSUE_TITLE}\n\n{report}\nThis warns; it doesn't fail the run. The owner is told in an issue.\n"
        )
    print(
        f"::warning title={ISSUE_TITLE}::Over a Slow line, which warns and doesn't fail the run. See the run's summary."
    )
    try:
        told = tell_the_owner(report)
    except subprocess.CalledProcessError as failed:
        print(f"Couldn't open or comment on the Slow-line issue: {failed.stderr}")
        return 1
    print(f"The owner is told: {told}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
