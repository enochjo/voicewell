# 41. Code carries only promises; the reasoning lives in ADRs

**Status:** Today's approach, open to change by a new ADR (ADR 61).

Comments in the code carry promises, what callers of an interface may rely on, and nothing that explains the inside. A promise is written before the code it describes and reviewed as the design. Reasoning lives outside the code: reasoning that spans modules in an ADR, a concept in the glossary, a measurement in a research note. This extends ADR 21's interfaces. The one comment allowed inside is a single line saying why, pointing to where the reasoning lives.

We chose this because agents write and read most of the code. An agent reads an inside faster than a comment explaining it, so explanatory comments only go stale and mislead. But no amount of reading tells it which behaviour is promised and which is an accident. Agents also write working, shallow code easily, so a promise written first is the cheapest check of depth.

## Considered options

- **Ousterhout's comments in full, on every class and function, explaining the inside.** Rejected. They repeat what an agent reads directly, and they go stale.
- **Comments that only say why.** Rejected. That forbade promises, so callers read the inside and relied on accidents.
- **Comments written afterwards in one sweep.** Rejected. Comments written to pass a check describe the code rather than test its design.
