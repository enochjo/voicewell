# 103. Decisions live in a few ADRs, fixed by the owner or today's approach, and a comment says only what the code can't

**Status:** Fixed by the owner: the two kinds of ADR, how an ADR changes, what gets no ADR, and how research notes and numbers count (from old ADR 61 and spec #359). Today's approach, open to change by a new ADR: a comment says only what the code can't show (spec #561), and the engineering rules and tests (from old ADRs 41 and 55).

**Absorbs:** ADR 101, unchanged except its comment rule (spec #561); ADR 101 had absorbed ADR 61, as amended by spec #359, ADR 41 and ADR 55.

## The kinds of ADR, and how one changes

Each ADR's status line says which kind it is. **Fixed by the owner** means the owner decided it and only the owner changes it; where only part of an ADR is fixed, the status line names that part. **Today's approach** means the best way found so far, with what was tried and what was learned: a head start, not an order. What Voicewell is for and how it is judged is ADR 100. To see everything that is fixed, read the status lines: there is no separate list to keep in step.

To change an ADR, write a new one that replaces it, with the Bench results behind the change, and the owner accepts or rejects it at merge. The new ADR lists the numbers of the ADRs it absorbs, and an ADR no longer in force is deleted, kept only in git history. Where two absorbed ADRs disagree, the later one's decision is kept and the new text says so.

**Where a file goes, or where a list lives, never gets an ADR.** An ADR records a decision someone would otherwise reverse: what a module owns, what it promises, what was rejected and why. Where code sits follows from what it knows (ADR 102), and is read from the code itself.

A research note is history: what was measured, and what the earlier build did. It is evidence for a value, never a list of rules to build, and a guard it describes is built only when someone would notice its absence (`CODING_STANDARDS.md`, Handle only the cases that happen).

A number in the docs is either **measured**, with a link to the research note behind it, or an **unmeasured starting value** to be tuned. Only the measured ones are evidence.

We chose this so that the reasons live in one place, the ADRs, and nothing else repeats them, and so that an agent learns one rule by reading one ADR. A separate vision page summarising the ADRs was dropped because it was a second copy that went stale.

## A comment says only what the code can't show; the reasoning lives in ADRs

A comment says only what the code can't show: a promise a caller can rely on that the code doesn't make obvious, or a one-line why pointing to an ADR. It never restates the code or an ADR. A promise is written before the code it describes and reviewed as the design. Reasoning lives outside the code: reasoning that spans modules in an ADR, a concept in the glossary, a measurement in a research note. This extends the modules' small interfaces (ADR 102).

We chose this because agents write and read most of the code. An agent reads code faster than a comment restating it, so a restating comment only goes stale and misleads, and a comment repeating an ADR is a second copy to keep true. But where the code doesn't make it obvious, no amount of reading tells an agent which behaviour is promised and which is an accident. Agents also write working, shallow code easily, so a promise written first is the cheapest check of depth.

## Engineering rules follow named standard sources, and the tests are living documentation

How the code is built follows named, established sources, and the coding standards cite the source of each rule: John Ousterhout's *A Philosophy of Software Design* first, then Alistair Cockburn's ports and adapters, Steve Freeman and Nat Pryce's *Growing Object-Oriented Software, Guided by Tests*, and the testing chapters of *Software Engineering at Google*. Where a single rule comes from another established author, the standards name that author beside it. A rule with no standard source behind it is kept only when an ADR gives its reason. The standards use the field's own words (module, interface, port, adapter, fake, seam), which agents already know from millions of codebases, and keep the glossary's words for the product itself.

The tests are the product's **living documentation** (Gojko Adzic, *Specification by Example*): once a spec is closed, reading the tests' names says what the product promises. So each test checks one behaviour a person or caller would notice, is named for it as a short sentence, and writes its expected answer out by hand from the product's rules. A number the product promises, such as the 90-day refund window, is tested. A number that exists only inside the code, such as how much of a log is kept, is not. An awkward case is designed away before it is tested (Ousterhout's "define errors out of existence"). Agents left to themselves add tests with every change until the suite becomes a blob of long-named tests of edge cases and internal numbers; every rule here is aimed at one way that happens.

Well-known lint rules that catch real bugs are on from the first commit. Only the checks this project writes for itself must earn their place.

## Considered options

- **An ADR for each placement of a file or list.** Rejected. That is how 68 ADRs piled up in a week, many recording where something lives and some superseding each other within two days, until the ADRs read as a change log.
- **Keeping a superseded ADR with a "Replaced by" status line.** Rejected. An agent had to read a chain of them to learn one rule; git history keeps the old text for anyone who needs it.
- **Ousterhout's comments in full, on every class and function, explaining the inside.** Rejected. They repeat what an agent reads directly, and they go stale.
- **Every promise in full, on every interface and setting (ADR 101).** Rejected. Comments restated the code beneath them and repeated the ADRs, a fifth to a third of every Bench file (spec #561).
- **Comments that only say why.** Rejected. That forbade promises, so callers read the inside and relied on accidents. The rule here differs by keeping a promise where the code doesn't make it obvious.
- **Comments written afterwards in one sweep.** Rejected. Comments written to pass a check describe the code rather than test its design.
- **Rules grown from experience, without a named source.** Rejected. The owner can't tell which of them help.
- **Private words for these ideas (front door, plug, Real adapter, Stand-in).** Rejected. Agents had to guess what they meant, while the standard words recruit what they already know.
- **Tying each test to a numbered user story, with a cap on tests per story.** Rejected. Specs close and their numbers point nowhere; tracing requirements to tests is the practice of regulated fields and costs more than it returns here.
- **"Checks are earned" for every check, lint rules included.** Rejected. Off-the-shelf lint rules cost nothing to keep, and a clean sheet has no backlog of breaches to fix.
