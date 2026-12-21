## Testing

- Run the Tests for what you touched with the test runner: one seam's file alone, `uv run pytest tests/<file>` for a Python seam or `uv run node_modules/.bin/vitest run tests/<file>` for the Phone page's and the Viewer's; `scripts/test` runs them all.
- Run the Static checks with `scripts/check`.
- After changing the Phone page's look or motion, run the drawing test, `uv run node_modules/.bin/vitest run tests/phone_page_drawn.test.ts`, then look at the contact sheets it writes, one per kind of place, in `phone_page/shots/contact sheets/`; the Shots and Filmstrips they gather are beside them in `phone_page/shots/`.
- Describe motion only by quoting the numbers in its Motion report (`phone_page/shots/<film>.motion.json`); never call motion smooth by eye.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for `enochjo/voicewell`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Uses the default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
