## Testing

- Run tests only with `scripts/test <name>…`: a file, a Screen, or part of a test's name.
- Before a pull request, test every Screen you touched.
- Look changed? Check the contact sheets, run `design-review`, attach the sheets to the pull request.
- zsh: quote patterns holding `*`.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for `enochjo/voicewell`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Uses the default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
