## Testing

- Test only what your change needs, with `scripts/test <name>…`.
- See the Phone page with `scripts/picture "<moment>"`, and with `--on chromium` as Android shows it.

## Pull requests

Before opening or editing one, read `docs/agents/pull-requests.md`.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for `enochjo/voicewell`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Bugs

When you find a bug that is on `main`, file it as a GitHub issue before you finish, even if you fix it in the same session. Read `docs/agents/bugs.md` first.

### Triage labels

Uses the default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
