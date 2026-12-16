"""On GitHub, tells the owner when this run of the Tests went over its Time budget: warns on the pull request's
check page, and opens the one Time-budget issue, labelled needs-triage, or comments on it while it is open. Exits 1 only
when it couldn't tell the owner, and 2 off GitHub. Two runs crossing at the same moment can each open an issue."""

import json
import os
import subprocess
import sys

from check_runs import OVER_THE_BUDGET_ADVICE, TimedRun, as_duration, saved_crossing

ISSUE_TITLE = "The tests are over their Time budget"
ISSUE_LABEL = "needs-triage"
ABOUT_THE_ISSUE = (
    "A GitHub run of the Tests went over the Time budget. Going over the Time budget warns; it never fails a run.\n\n"
    f"{OVER_THE_BUDGET_ADVICE} Each later run over the budget adds a comment here while this issue is open.\n\n"
)


def as_markdown(crossing: TimedRun) -> str:
    """A run over its Time budget, as the owner reads it: its time against the budget, and its slowest."""
    lines = [f"**{crossing.time_against_budget()}**.", "", f"The {len(crossing.slowest)} slowest:", ""]
    lines += [f"- {as_duration(timed.seconds)}  {timed.name}" for timed in crossing.slowest]
    return "\n".join(lines)


def gh(*arguments: str, stdin: str | None = None) -> str:
    """What the GitHub command line printed, run against this repository with the run's own token."""
    return subprocess.run(["gh", *arguments], input=stdin, capture_output=True, text=True, check=True).stdout


def tell_the_owner(report: str) -> str:
    """Comments on the open Time-budget issue, or opens it when none is open, and gives the comment's or issue's
    link."""
    # Listed rather than searched: GitHub's search can miss an issue opened moments before.
    listed = json.loads(gh("issue", "list", "--state", "open", "--limit", "1000", "--json", "number,title"))
    open_issues = sorted(issue["number"] for issue in listed if issue["title"] == ISSUE_TITLE)
    if open_issues:
        return gh("issue", "comment", str(open_issues[0]), "--body-file", "-", stdin=report).strip()
    body = ABOUT_THE_ISSUE + report
    return gh("issue", "create", "--title", ISSUE_TITLE, "--label", ISSUE_LABEL, "--body-file", "-", stdin=body).strip()


def main() -> int:
    """Tells the owner when this run crossed the Time budget: 0 when told or nothing to tell, 1 when telling failed."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        print("Only the Tests' run on GitHub tells the owner; on the Mac, scripts/test prints the warning.")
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
    crossing = saved_crossing()
    if crossing is None:
        print("Under the Time budget, or no passing run of the tests: nothing to tell the owner.")
        return 0
    report = f"Run: {run_link}\nPull request: #{pull_request}, at {commit}\n\n{as_markdown(crossing)}\n"
    with open(summary_file, "a") as summary:
        summary.write(
            f"## ⚠️ {ISSUE_TITLE}\n\n{report}\nThis warns; it doesn't fail the run. The owner is told in an issue.\n"
        )
    print(
        f"::warning title={ISSUE_TITLE}::Over the Time budget, which warns and doesn't fail the run. See the run's summary."
    )
    try:
        told = tell_the_owner(report)
    except subprocess.CalledProcessError as failed:
        print(f"Couldn't open or comment on the Time-budget issue: {failed.stderr}")
        return 1
    print(f"The owner is told: {told}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
