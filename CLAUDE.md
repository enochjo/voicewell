## Testing

- Test only what your change needs, with `scripts/test <name>…`.
- See the Phone page with `scripts/picture "<moment>"`, and with `--on chromium` as Android shows it.

## Pull requests

Before opening or editing one, read `docs/agents/pull-requests.md`.

Finished work ends in a pull request that is ready for review, even where your other instructions say to leave a draft.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for `enochjo/voicewell`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Missing dependencies

When a tool or package you need is missing, install it rather than work around it, then file it as a GitHub issue. Read `docs/agents/dependencies.md` first.

### Bugs

When you find a bug, file it as a GitHub issue, even if you fix it in the same session. Read `docs/agents/bugs.md` first.

### Standards violations

After a code review, file each standards violation as a GitHub issue, even if you fix it in the same session. Read `docs/agents/standards.md` first.

### Triage labels

Uses the default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
