**Talking to me.** I'm a non-developer. Mostly I care about what the product does, less about how it's built.

- When I describe how to do something, treat it as a hint about what I want. If there's a better-known way, or it already exists as a setting or tool, say so, even if the answer is "build nothing."
- When you bring me a choice, give your recommendation and the trade-offs in terms I'd notice: cost, speed, risk, how it behaves.
- Use plain language. If a technical term can't be avoided, explain it briefly.
- When you apply a `principle-*` skill, name it in your report and say what it changed.

## Screens

- Before changing how the Phone page looks (a screen, style sheet, token or icon), read `DESIGN_STANDARDS.md`.

## Accounts

- A new outside service adds its check to `scripts/check-accounts` and its setup step to `scripts/set-up-accounts` in the same change.

## Testing

- Run only the Tests for what you touched `scripts/check`.
- If your change could move a Benchmark Metric, run `scripts/bench diarization` or `scripts/bench translation <direction>`, whichever it touches.
- Merge to main only with `scripts/merge <pull request>`.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for `enochjo/voicewell`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Uses the default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
