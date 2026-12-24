# Rebuilding Voicewell

Voicewell is being rebuilt from an empty codebase, so that code that breaks a rule is refused by a deterministic check. How to get there is up to you.

**The 20 rules are deterministic checks.** They are not guidelines to keep in mind, and no agent judges them. Most are lint rules, built in or custom, and the rest are type checking, mutation testing and the gate that runs them. The same code gets the same pass or fail, every time. `scripts/check` runs them all before each push, and one failure refuses the push. A rule that is only written down, or that needs someone's opinion, isn't finished.

- [design.md](design.md): the design to build. Read this first.
- [promises.md](promises.md): what Voicewell must do, and the limits it must live with. If the design and a promise differ, the promise wins.
- [checks.md](checks.md): the 20 rules, each with the exact check that enforces it. No rule has an exception. If code breaks a rule, the code changes.
- [benchmark-before.md](benchmark-before.md): the figures to match, and how much worse still counts as no worse.

## What the owner has decided

- Nobody uses Voicewell yet. Start with empty data, and never write code whose only job is to read something old.
- When there is a choice, take the simpler code.
- Not wanted now: a warning before a session ends itself, keeping the screen on, leaving a Group, opening Benchmark runs made by the old app, ending a session from another phone.
- The voiceprints saved before 23 December 2026 are deleted when the new app goes live.

Delete this folder once the rebuild is finished.
