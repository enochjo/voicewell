## Testing

- `scripts/test <name>…` is the one way to run a test. Name what you changed: a test file, a Screen's whole name, part of a test's name, or a file then part of a name to look for in it alone. All the Tests run only on GitHub.
- After changing the Phone page's look or motion, run `scripts/test "<Screen>"…` on the Screens you changed, then look at `phone_page/shots/contact-sheets/`. Once they look right, and before opening the pull request, call the `design-review` skill on them. In the pull request, show the Before-and-after clips `scripts/before-and-after <ref> "<Screen>"…` makes of those Screens.
- Describe motion only by its Motion report's numbers, `phone_page/shots/<film>.motion.json`, never by eye.
- The shell is zsh: quote every pattern holding `*`, as in `--include='*.py'`, or the command doesn't run.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for `enochjo/voicewell`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Uses the default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
