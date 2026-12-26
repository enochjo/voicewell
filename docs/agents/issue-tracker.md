# Issue tracker: GitHub

Issues and specs for this repo live as GitHub issues. Use `gh api` with GitHub's REST addresses, such as `gh api repos/enochjo/voicewell/issues/<n>`. `gh issue` and `gh pr` go through GraphQL, which Claude Code's cloud refuses. If `gh` is missing: `brew install gh`, or `sudo apt install gh` on Linux. Listing issues this way also returns pull requests: leave out whatever has a `pull_request` key.

## Pull requests as a triage surface

**PRs as a request surface: no.**

## When a skill says "publish to the issue tracker"

Create a GitHub issue.

## When a skill says "fetch the relevant ticket"

Read the issue and its comments, which have an address of their own: `issues/<n>/comments`.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a single issue with **child** issues as tickets.

- **Map**: a single issue labelled `wayfinder:map`, holding the Notes / Decisions-so-far / Fog body.
- **Child ticket**: a sub-issue of the map: POST `sub_issue_id` to `issues/<map>/sub_issues`. Labels: `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`). Once claimed, the ticket is assigned to the driving dev.
- **Blocking**: GitHub's **native issue dependencies**: POST the blocker's `issue_id` to `issues/<child>/dependencies/blocked_by`. A ticket is unblocked when every blocker is closed.
- Both ids are the issue's `id`, not its `#number`, and are sent as numbers, with `-F`.
- **Frontier query**: list the map's sub-issues, keep the open ones with no assignee and `issue_dependencies_summary.blocked_by` at 0, which counts open blockers only; first in map order wins.
- **Claim**: assign the ticket to the login that `gh api user` gives, the session's first write.
- **Resolve**: comment with the answer, close the ticket, then append a context pointer (gist + link) to the map's Decisions-so-far.
