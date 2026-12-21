## Testing

- Run the Tests for what you touched: one program's test file alone, which sits beside it named for it (`test_<program>.py` or `<program>.test.ts`), with `scripts/test <file>`; `scripts/test` runs them all. Every command here installs what the lock files pin by itself; never install by hand or link another checkout's `node_modules`, and if one says a tool is missing, run `scripts/set-up`.
- Run the Static checks with `scripts/check`. To re-run only the ones that failed, name a part of each one's name: `scripts/check "the Phone page's types"`.
- After changing the Phone page's look or motion, make a Drawing with `scripts/shoot` (or of some Scenes only, in seconds, with `scripts/shoot "<Scene>"…`, each a whole name or a start ending in `*`; on a clean tree whose whole Drawing already passed, it puts that Drawing back at once), then look at the contact sheets it writes, one per kind of place in pages, in `phone_page/shots/contact-sheets/`; the Shots and Filmstrips they gather are beside them in `phone_page/shots/`. The Drawing's index, `phone_page/shots/index.json`, lists every file by its readable name, Scene and taps, with the tree drawn, whether the Drawing is partial, and its timings.
- Describe motion only by quoting the numbers in its Motion report (`phone_page/shots/<film>.motion.json`, found by the film's name in the index); never call motion smooth by eye.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for `enochjo/voicewell`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Uses the default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
