# Coding standards

The rules a change is held to at review. Each names its source and ends with how it is held: *checked* when a check fails on a breach, naming the rule; *judged* when only review can tell. A reviewer never accepts a breach of a ★ rule.

**Words.** A **module** hides a whole job behind its **interface**. A **port** is the interface through which the app uses one outside system; an **adapter** connects a port to the real system; a **fake** stands in for the real system in tests; a **Replay** answers from what the real system once said, for the Bench. A **seam** is the outer edge of one separately deployed program, where tests enter. Product concepts use the glossary's words.

## Design

The rules below fight complexity: change amplification, cognitive load and unknown unknowns (Ousterhout ch. 2).

★ **Modules are deep.** A module offers whole jobs through a small interface and hides much behind it (Ousterhout ch. 4). A module that only passes a call or value on is merged or given a real job (ch. 7, pass-through methods). Modules are layered one way and used only through their interfaces, which offer only what is used from outside. A reader new to a module can say where any value in it comes from within half a minute. Depth holds at every size: many small classes or functions that each hide little are merged into fewer, deeper ones (ch. 4, classitis). A value passed through layers that don't use it reaches the one that does directly (ch. 7, pass-through variables). *Signs in a diff:* a new class or function that only one other calls and that hides less than its interface shows; a new input added to several functions only to hand it on. *Layering and interfaces checked; depth judged.*

★ **Each design decision lives in one module.** A format, protocol, domain rule, tuned value or stored-record layout is known to one module only; if changing it means editing two, the boundary is wrong (Parnas, information hiding; Ousterhout ch. 5, information leakage). Split code by what it knows, never by the order of its steps (ch. 5, temporal decomposition). *Judged.*

★ **Handle only the cases that happen** (Beck and Fowler, YAGNI; Ousterhout ch. 6). A special case, meaning a guard, re-check, fallback or error path for one odd situation, is added only when someone would notice its absence: what a person would see, hear, lose or pay without it, said in the pull request. Otherwise the normal path is shaped to cover it. That an earlier build, ADR or research note had a guard is not that reason. An interface is general enough that today's uses share one route; the code behind it handles only today's cases. *Signs in a diff:* a new branch, check or function for a situation no issue, ADR or person needs; a value checked again after the module that owns it checked it; one function per caller's need where one general function would serve them all. *Judged.*

★ **Pull complexity downwards.** A simple interface matters more than a simple implementation: a module handles its own hard cases rather than handing them to callers as options or settings (Ousterhout ch. 8). A case is pulled down only when it belongs to the module's job, spares more than one caller, and shrinks the interface. Prefer a required input, or two functions, to an optional input that changes what a function does. *Signs in a diff:* a new optional input or setting whose right value only the module knows; two callers handling one call's result the same way; an interface widened so callers can do what the module could. *Judged.*

★ **Define errors out of existence** (Ousterhout ch. 10). In order of preference, a failure is: defined away, so an ask whose goal already holds succeeds; masked inside the module that meets it, when it can recover completely; aggregated, caught by one handler at the top of a request, task or program; or raised, only when the caller can act on it. A case correct code can't reach is asserted and stops the program. Not knowing the right behaviour is never a reason to raise or stop: the author decides by the quality goals and the ADRs and names the choice in the pull request. What does fail is caught where it is expected, or recorded with its traceback. Whoever starts a thread, task or process keeps hold of it, so its failure fails what it was part of (structured concurrency). *Signs in a diff:* a new failure whose callers only log it, re-raise it or swap in a default; the same handler around one call in several callers; a failure that says a case is unsupported or unknown; a choice of behaviour the pull request doesn't name. *Swallowed failures and unowned tasks checked; what to raise judged.*

★ **Outside systems are ports, handed in** (Cockburn, ports and adapters; Seemann, composition root). A module is handed the outside systems it uses by a startup or the Bench, so each can be swapped for its fake or Replay. Each port has one adapter, at most one fake and at most one Replay, kept beside the port in the module that owns it. Time is a port, read only through the one shared clock. Only a startup and the Bench build adapters. *Checked.*

**A Phone surface is a functional core with an imperative shell** (Bernhardt). One pure piece turns messages and the person's actions into what to show and do; a thin runner only does and draws. The Phone page has one pure piece and one runner. What a line shows is decided in the Session app. *Judged.*

**Make illegal states unrepresentable** (Minsky). A choice among a fixed set of options names every option, with no catch-all. Two yes/no flags that must change together are one choice. *Checked where the type checker sees the choice; elsewhere judged.*

**Settings fail fast** (Shore). Settings are all read and checked when a program starts, before any work, so a missing or wrong setting fails at once and names itself. *Judged.*

## Code

★ **An interface comment states its promise, briefly** (Ousterhout ch. 13, 15). A comment on a module, class, function or setting says what callers may rely on, in the job's terms: what it gives, when it fails, and any order calls must come in. It says only what the name and types don't, and is left out when they say it all. It never says how the work is done: no steps, no other functions, no constants inside, and no library, model, record layout, issue or spec number. A setting's comment gives what it controls, its unit and the research note behind its value. A promise that can't be short without describing the inside marks a shallow module: the module is reshaped, not the comment lengthened. Write plain, short sentences. A change that alters behaviour rewrites its promise in the same change. *Length checked: at most 2 lines on a function, 4 on a class or module; the rest judged.*

**An inside comment says why, in a line**, in the glossary's terms, and never what the code does. A tuned number names its measurement, or says it was guessed (Ousterhout ch. 12); a file whose tuned numbers are all unmeasured may say so once at its top. Nothing else is explained inside the code: a deliberate departure from Ousterhout, and a reviewer doesn't ask for more. *Length checked: at most 2 comment lines in a row; the rest judged.*

**Names say precisely what a thing holds or does**; the wider a name reaches, the more it must say (Ousterhout ch. 14). *Judged.*

**Do the same thing the same way** (Ousterhout ch. 17). Where the code already has a way of naming, handling a failure, receiving an outside system or laying out a module, new code uses it. A better way replaces the old one everywhere, or isn't brought in. *Judged.*

**The formatter decides layout, and the linter's bug rules hold.** Where a lint rule misreads correct code, one mark where the code sits names the rule and says why the code is correct. *Checked.*

## Changing code

**Program strategically** (Ousterhout ch. 3). A change gives the job to the module that should own it, reshaping that module where needed, rather than patching around it. Design problems in the modules a change edits are fixed in their own commit when the fix changes no interface other modules use; other problems found are filed as issues. *Judged.*

**Design it twice** (Ousterhout ch. 11). A change that creates a module, or changes an interface other modules use, names in its pull request one other design for that interface and why it lost. *Judged.*

**Measure before making code faster** (Ousterhout ch. 20). A change made for speed names the measurement that showed the need and the one that shows the gain. The path every beat of a session takes is kept short and plain, with rare cases off it. *Judged.*

**Breaches are fixed, never listed.** A breach a check finds is fixed before the change merges; there are no lists of known breaches. *Checked.*

## Tests

The tests are the product's living documentation: their names say what the product promises.

★ **Tests enter only at the seams** (Freeman and Pryce; *Software Engineering at Google* ch. 12, test via public APIs): a session, the Front desk, the Bench and the tooling, each from the outside; the Phone page's pure piece; and Watching's data half. Each seam has one test file, named for it and listed once, with what its test may import, in `pyproject.toml`'s `[[tool.voicewell.test-seams]]`. No tests, fakes or fixtures anywhere else. A test reaches a program only through its seam's interface, never a module inside it. Each feature's tests sit together in one test class named for the feature, and the one check command prints every test's name grouped by program and feature. *Place and imports checked; grouping by feature judged.*

**No test runs a browser** while the Bench is the work; the Checks build both pages. *Checked: the shape check flags a browser test library anywhere.*

★ **Each test checks one behaviour a person or caller would notice**, with as many checks as it needs, and its name says that behaviour as a short sentence, such as "a refund is refused while hosting" (*Software Engineering at Google* ch. 12, test behaviours, not methods; North, behaviour-driven development). Break what callers rely on and the test fails; reshape the inside and it still passes (Beck, *Test Desiderata*, structure-insensitive). It checks what comes out at the seam and the state a fake is left in, never which calls were made to a fake or in what order. *Judged.*

★ **Design an awkward case away before testing it** (Ousterhout ch. 10). When a function has an edge case, first reshape it so the case can't happen. A test of an edge case stays only when a person or caller relies on the case, and the pull request says why it couldn't be designed away. *Judged.*

★ **One test per behaviour.** A new check of a behaviour that already has a test goes into that test, and a change that makes a test redundant deletes it in the same change. A pull request that adds a test names the new behaviour. *Judged.*

**Expected answers are written out by hand**, never computed the way the code computes them (*Software Engineering at Google* ch. 12, don't put logic in tests). *Judged.*

**Fake only what lies outside the program under test**, each by its port's one fake (*Software Engineering at Google* ch. 13, prefer fakes). That is RunPod, Stripe, Google sign-in, the translator, cloud storage, the clock, and the speech and speaker models; at the Front desk's seam, a session's GPU, through Renting's Session GPUs port; at the Bench's seam, the GPU listener, through the Listener's fake, and Claude Code, through its process starter's fake; at the tooling's seam, GitHub and the clock, through a fake `gh` and a fake `sleep` the test file writes. Nothing inside the program under test is faked, and mocking libraries are not used. *Checked.*

**The suite stays under its Slow line**, set from GitHub's runs of the Tests. A run over it passes with a warning; only the owner decides whether to trim tests or, with a new ADR, raise the line. An agent only reports the time, never re-running, editing or deleting a test for speed. A run still going at its Hang stop fails as stuck. When a test blocks a design change, change the test, not the design. *Slow line and Hang stop checked; the rest judged.*
