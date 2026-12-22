## Testing

- `scripts/test <file>` runs one program's Tests, in the file beside it; `scripts/test` runs them all.
- `scripts/check` runs the Static checks; `scripts/check "<part of a name>"` runs some.
- After changing the Phone page's look or motion, run `scripts/shoot "<Screen>"…`, or `scripts/shoot` for every Screen, then look at `phone_page/shots/contact-sheets/`. In its pull request, show the Before-and-after clips `scripts/before-and-after <ref>` makes.
- Describe motion only by its Motion report's numbers, `phone_page/shots/<film>.motion.json`, never by eye.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for `enochjo/voicewell`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Uses the default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
