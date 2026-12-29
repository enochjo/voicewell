## Where to work

- Work happens in a cloud session. Only `scripts/picture`, `scripts/design-sheet` and `src/voicewell/test_faked_voicewell.py` need the owner's Mac, for its simulated iPhone.
- Reach the Mac through the folder the owner connects: push your branch, then check it out there. If no Mac is connected, go on without it, and say in the pull request what is still to be looked at.
- Keys: `docs/accounts.md`.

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
