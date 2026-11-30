# 61. Every ADR is fixed by the owner or today's approach, and changes only by a new ADR

**Status:** Fixed by the owner. ADR 76 replaces ADR 60 as what Voicewell is for and how it is judged.

Each ADR's status line says which kind it is. **Fixed by the owner** means the owner decided it and only the owner changes it; where only part of an ADR is fixed, the status line names that part. **Today's approach** means the best way found so far, with what was tried and what was learned: a head start, not an order. What Voicewell is for and how it is judged is ADR 60. To see everything that is fixed, read the status lines: there is no separate list to keep in step.

To change an ADR, write a new one that supersedes it, with the Bench results behind the change, and the owner accepts or rejects it at merge.

A research note is history: what was measured, and what the earlier build did. It is evidence for a value, never a list of rules to build, and a guard it describes is built only when someone would notice its absence (`CODING_STANDARDS.md`, Handle only the cases that happen).

A number in the docs is either **measured**, with a link to the research note behind it, or an **unmeasured starting value** to be tuned. Only the measured ones are evidence.

We chose this so that the reasons live in one place, the ADRs, and nothing else repeats them. A separate vision page summarising the ADRs was dropped because it was a second copy that went stale.
