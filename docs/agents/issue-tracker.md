# Issue tracker: GitHub

Issues and specs for this repo live as GitHub issues. Use the `gh` CLI for all operations.

## Conventions

- **Create an issue**: `gh issue create --title "..." --body "..."`. Use a heredoc for multi-line bodies.
- **Read an issue**: `gh issue view <number> --json number,title,body,labels,comments`.
- **List issues**: `gh issue list --state open --json number,title,body,labels,comments --jq '[.[] | {number, title, body, labels: [.labels[].name], comments: [.comments[].body]}]'` with appropriate `--label` and `--state` filters.
- **Make an issue a sub-issue of a parent**: `gh issue create --parent <parent> ...`, or `gh issue edit <parent> --add-sub-issue <child>` afterwards (`gh` 2.94+). Older `gh`: `gh api --method POST repos/<owner>/<repo>/issues/<parent>/sub_issues -F sub_issue_id=<child-db-id>` (database id, as in **Blocking** below). Without sub-issues, put `Part of #<parent>` at the top of the child body.
- **Comment on an issue**: `gh issue comment <number> --body "..."`
- **Apply / remove labels**: `gh issue edit <number> --add-label "..."` / `--remove-label "..."`
- **Close**: `gh issue close <number> --comment "..."`

Infer the repo from `git remote -v`; `gh` does this automatically when run inside a clone.

## Showing pictures in an issue or PR

An issue, comment or PR that describes the Phone page's look or motion shows the pictures inline, never a local path (the owner can't open a worktree's files).

1. Make the Drawing: `scripts/shoot [Scene…]`. Its index, `phone_page/shots/index.json`, names every picture.
2. Publish the pictures you cite, each by the file name or readable name the index gives it: `scripts/shoot --publish host-at-start.png contact-sheets/start-page-1.png`. Each goes up once, through the `gh` first on `PATH` and its own sign-in, as a private attachment of the repository `gh` works on; a record in the git directory every worktree shares maps each picture's SHA-256 to its address, so publishing it again, from any worktree, uploads nothing.
3. Paste the Markdown it prints, one `![readable name](https://github.com/user-attachments/assets/<id>)` a picture, into the body or comment, whether posted with `gh issue`, `gh pr` or `gh api`. GitHub shows it, on the web and in its apps, only to those who can read the repository; in notification emails it shows for a few minutes only.

Or attach a picture as you post: `gh issue comment <number> --attach "phone_page/shots/host-at-start.png#Host at Start" --body "..."` (also on `gh issue create|edit` and `gh pr create|edit|comment`).

Only pictures are published; for motion, quote the Motion report's numbers in the text.

A PR that changes the Phone page's look shows what its change did: commit, then run `scripts/shoot --compare <ref>` (usually `main`) and paste what it prints into the PR body. It lists every Shot and Filmstrip that differs between the two trees' Drawings, each with its published picture before and after, and none that didn't change. It reads each Drawing from the passes every worktree shares and draws only a tree with none stored (the ref's in a worktree it makes and removes), then leaves this tree's Drawing in `phone_page/shots/`.

A hook in `.claude/settings.json` (`scripts/pictures_shown.py`) refuses a `gh issue` or `gh pr` create, comment or edit, or a `gh api` call on issues, pull requests or GraphQL, whose text, or body file, cites a local picture path without showing that very picture, published or attached.

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; `/triage` reads this flag.)_

When set to `yes`, PRs run through the same labels and states as issues, using the `gh pr` equivalents:

- **Read a PR**: `gh pr view <number> --comments` and `gh pr diff <number>` for the diff.
- **List external PRs for triage**: `gh api --paginate 'repos/{owner}/{repo}/pulls?state=open' --jq '.[] | select(.author_association | IN("OWNER","MEMBER","COLLABORATOR") | not) | {number, title, author: .user.login, author_association, labels: [.labels[].name]}'`.
- **Comment / label / close**: `gh pr comment`, `gh pr edit --add-label`/`--remove-label`, `gh pr close`.

GitHub shares one number space across issues and PRs, so a bare `#42` may be either: resolve with `gh pr view 42` and fall back to `gh issue view 42`.

## When a skill says "publish to the issue tracker"

Create a GitHub issue.

## When a skill says "fetch the relevant ticket"

Read it as in **Read an issue** above.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a single issue with **child** issues as tickets.

- **Map**: a single issue labelled `wayfinder:map`, holding the Notes / Decisions-so-far / Fog body. `gh issue create --label wayfinder:map`.
- **Child ticket**: an issue linked to the map as a GitHub sub-issue (see **Make an issue a sub-issue of a parent**). Where sub-issues aren't enabled, add the child to a task list in the map body and put `Part of #<map>` at the top of the child body. Labels: `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`). Once claimed, the ticket is assigned to the driving dev.
- **Blocking**: GitHub's **native issue dependencies**, the canonical, UI-visible representation. Add an edge with `gh api --method POST repos/<owner>/<repo>/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-db-id>`, where `<blocker-db-id>` is the blocker's numeric **database id** (`gh api repos/<owner>/<repo>/issues/<n> --jq .id`, _not_ the `#number` or `node_id`). GitHub reports `issue_dependencies_summary.blocked_by` (open blockers only, the live gate). Where dependencies aren't available, fall back to a `Blocked by: #<n>, #<n>` line at the top of the child body. A ticket is unblocked when every blocker is closed.
- **Frontier query**: list the map's open children (`gh issue list --state open`, scoped to the map's sub-issues / task list), drop any with an open blocker (`issue_dependencies_summary.blocked_by > 0`, or an open issue in the `Blocked by` line) or an assignee; first in map order wins.
- **Claim**: `gh issue edit <n> --add-assignee @me`, the session's first write.
- **Resolve**: `gh issue comment <n> --body "<answer>"`, then `gh issue close <n>`, then append a context pointer (gist + link) to the map's Decisions-so-far.
