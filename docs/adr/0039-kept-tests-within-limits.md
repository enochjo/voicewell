# 39. Kept tests, within limits

**Status:** Today's approach, open to change by a new ADR (ADR 61). ADR 70 adds a fourth seam, the Bench from the outside, and ADR 86 a fifth, the tooling from the outside. ADR 73 supersedes its Full checks before every push, its two-minute budget, its pruning, its rule that the budget is never raised, and the journeys' own limit: the Full checks pass on GitHub before main, a push runs the Fast checks, and a slow run warns against a Slow line. ADR 88 amends where a fake is offered: from its own module beside the port, not through the module's interface. Its other rules stand.

Tests are kept in the repository, held by limits that stop them growing until they block a redesign. They test only what a person or caller relies on, they enter only at the three seams (a session from the outside, the Front desk from the outside, and the Phone page's pure piece), and they fake only what lies outside the program under test: the outside systems, and at the Front desk's seam a session's GPU, which is another program. The whole suite runs inside the checks, which one command runs on the Mac before every push; a push whose checks fail is refused. The suite fails the checks when a test fails or when it takes more than two minutes. A suite that outgrows that budget is pruned, never given more. While trying ideas, whoever makes a change runs only the tests of what they touched.

A check holds the tests to their shape: tests live only in the three seam test files, and a test reaches a program only through its seam's interface, so a test of a module's inside can't be written at all. Each behaviour has one test: a new check of a tested behaviour joins its test, and a change that makes a test redundant deletes it. The budget holds the suite's speed; this holds its size, because small fast tests still piled up under a time budget alone. The tests are the product's living documentation, each naming one behaviour a person or caller would notice (ADR 55).

The Phone page's journey tests are the one other kind of test (ADR 52). They drive the built page in a browser, one per thing a person does, under a time limit of their own outside the two-minute budget.

Each outside system has exactly one port, declared in the module that owns it, and beside it sit up to three things, all offered through that module's interface: its adapter, which talks to the actual system for the live app; at most one fake, which gives made-up answers from a short, readable script, for tests; and at most one Replay, which plays back answers the real system once gave, for the Bench. Renting's RunPod port, with its adapter and fake beside it, is built first and is the model the others follow. Time is one of these systems. It has one port, the shared clock, with the stepped clock as its fake. A fake is exercised by the seam tests and has no tests of its own. A fake could drift from the real system it stands in for, but RunPod and Stripe's test mode are used for real while the app is built, so drift shows there.

We chose this because keeping no tests left a refactor with nothing kept to show it changed no behaviour, and agents refactor often. The worry behind keeping none still holds: in the earlier build, kept tests and their fakes grew with every change until they cost more than they returned. Seams only, one test per behaviour, fakes for outside systems alone, one port per system with its adapters in one place, the design winning over a test, and a fixed time budget are each aimed at one way that growth happened. Quality is still not a test's job; the Bench judges it (ADR 22), and tests judge behaviour only.

The two-minute budget is the decision, not a tuning. It keeps the full suite cheap enough to run on every change, and it forces pruning before the suite grows large.

## Considered options

- **No kept tests, each change checked by tests left uncommitted.** Replaced. A refactor had nothing kept to show it changed no behaviour.
- **Many small tests of each module's inside.** Rejected. They break whenever an inside changes while nothing a caller relies on has.
- **A mocking library.** Rejected. A hand-written fake at the real port is one of the port's own adapters, while mocks replace whatever a test happens to call.
- **Each fake kept wherever its first user needed it, inside the Bench or beside a test.** Rejected. An agent looking for the fake of a system had no single place to look, and built a second copy instead.
- **One fake per system serving both tests and the Bench.** Rejected. Tests would hand-write recorded answers, and would break whenever a model build changed.
- **A few tests beside each fake, checking it keeps the real system's promises.** Rejected. They catch a drifting fake, but each is one more place for agents to add tests, and the owner's first concern is a suite that only grows.
- **Raising the budget as the suite grows.** Rejected. The budget is what keeps the suite from growing large.
