# Pull requests

- **Open it as a draft**, once its branch is pushed: `gh api repos/enochjo/voicewell/pulls -f title="..." -f head=<branch> -f base=main -F draft=true -F body=@<file>`.
- **Mark it ready as your last step**, once the work is finished and pushed: `gh pr ready <n>`, or in Claude Code's cloud `gh api -X POST repos/enochjo/voicewell/pulls/<n>/ccr/ready_for_review`. That runs GitHub's Tests, and so does each push after it.
- **A change to the app needs pictures**, taken with `scripts/picture` and looked at before it is marked ready. The Tests keep every Moment's, in both browser engines, as `pictures` on their run: link to that. Any other change needs none.

## Pictures on GitHub

The owner should see them without scrolling, in pull requests, issues and comments alike.

1. Upload them at full size with `gh`'s `--attach`.
2. Edit what you posted: each becomes `<a href="URL"><img src="URL" width="240"></a>`, three to a row of a `<table>`. A design sheet stands alone at `width="800"`.
