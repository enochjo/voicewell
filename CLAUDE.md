## Where to work

- On a Mac, do only what needs the simulated iPhone or the Keychain. Hand any other task to the cloud with `scripts/cloud <brief file>`.

## Linting

- Run `scripts/lint` as you work, not only before a push. It takes seconds, and each line says how to mend what it found.

## Testing

- Test only what your change needs, with `scripts/test <name>…`.
- See the Phone page with `scripts/picture "<moment>"`.

## Pull requests

Before opening or editing one, read `docs/agents/pull-requests.md`.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for `enochjo/voicewell`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Uses the default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
