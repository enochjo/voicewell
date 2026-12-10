# 150. Kept tests enter only at their seams and fake only what lies outside

**Status:** Today's approach, open to change by a new ADR (ADR 103).

**Absorbs:** ADRs 39, 70, 86 and 88. Where they differ, the later one is kept: ADR 70 made ADR 39's three seams four, and ADR 86 made them five; ADR 88 replaced ADR 39's fakes offered through a module's interface; ADR 73 (now ADR 151) replaced ADR 39's two-minute budget, its pruning and its "never raised" with the suite's Slow line; ADR 91 (now ADR 151) removed ADR 39's journey tests. ADR 88's "the Bench's fakes are loaded only when a test asks (ADR 72)" is replaced by #369: they are loaded with the Bench.

Tests are kept in the repository, held by limits that stop them growing until they block a redesign. They test only what a person or caller relies on, and are the product's living documentation, each naming one behaviour a person or caller would notice (ADR 103). Quality is not a test's job: the Bench judges it (ADR 140), and tests judge behaviour only. While trying ideas, whoever makes a change runs only the tests of what they touched. How fast the suite must be, and who trims it, is ADR 151's Slow line.

## The five seams

A test enters a program only at its outer edge, through one of five seams, each with one test file:

- **A session from the outside.**
- **The Front desk from the outside.**
- **The Phone page's pure piece.**
- **The Bench from the outside** (from old ADR 70).
- **The tooling from the outside** (from old ADR 86).

The seams are listed once, each with its one test file, the program its tests are printed under, and what its test may import: the program's startup or command, the interfaces of the modules offering the definitions it enters with, each fake it enters with from the fake's own module, and nothing deeper. A check, the shape check, holds tests to that: a test, or anything kept for tests such as a fake or fixture, anywhere but a seam's file fails it, and so does a test importing past its seam's interface. So a test of a module's inside can't be written at all. The one check command prints the tests under their programs, grouped by feature.

Each behaviour has one test: a new check of a tested behaviour joins its test, and a change that makes a test redundant deletes it. The Slow line holds the suite's speed; this holds its size, because small fast tests still piled up when only speed was held.

**A session's seam.** A test enters a session two ways: by its startup, for joining and the Front desk asks, and by playing a table of Simulated Phones, for everything heard. Playing a table is offered by the Played table, the module outside the eleven that also holds the Stand-in Phone and the Simulated Phone (ADR 102), so the session's test imports the Played table's interface, never a module inside it.

**The Bench's seam.** A test runs the Bench's command on a tiny Test clip set it makes for itself and puts on the Home shelf's fake, with RunPod, the Home shelf and the clock faked by their ports' fakes, and the Listener's fake standing in for the GPU listener on the GPUs the Bench rents, from a short script of who says what. It reads what a person or agent would: the results file, the Summary, and the state the fakes are left in, such as every GPU ended or a remade Recorded hearing kept on the Home shelf. It imports the Bench's interface, which offers each Bench stage's work with its outside services handed in (ADR 156), and each fake it enters with from the fake's own module: the Home shelf's beside its port, RunPod's beside Renting's port, the stepped clock beside the shared clock, and the Listener's beside Hearing's. These tests check what the Bench promises to do, never its scores: stopping before it plays a Test clip with no usable Recorded hearing, remaking the missing ones, its money rules, scoring a hand-written Transcript to the number the rules give, and reporting. The Bench still never passes or fails a change (ADR 140), and the Bench itself is never run in the checks; only its tests are. The owner chose this because the Bench rents GPUs with real money, and its money rules (a remake's one GPU on its one named Card, rented with a start-up command that deletes it when done and an hour after it boots; ADR 144) would otherwise be checked only by hand, leaving a refactor nothing kept to show it left them alone. The Bench is a place the app is put together (ADR 102), so it has an outer edge of its own, as the Front desk and a session do.

**The tooling's seam.** Its programs are the scripts that decide which checks run and whether code reaches main: `scripts/what-changed` and `scripts/merge`. A test runs a script as its callers do, as a command on a scratch copy of the repository, and reads what a caller would: the word printed, the exit code and what it said, and the state GitHub's fake is left in. Its test imports nothing from Voicewell.

- `what-changed` runs in a scratch git repository; each test commits a set of changed files and checks the word printed, one test per word: `documents` and `other`.
- `merge` runs with GitHub's one fake, a fake `gh` first on its path, which answers `merge`'s calls from a pull request kept in a file and reads each answer with `--jq` as gh does, using the jq library from the lock files. The clock is faked by a `sleep` that returns at once and adds up what it was asked to wait. Tests cover a green merge and a red check.

The fake `gh` and `sleep` are written into the scratch folder by the test file itself, as every fake used only by tests is kept in its seam's file. The fake `gh` refuses any call it doesn't know, so a new call in `merge` fails a test rather than passing quietly. The owner approved this seam (spec #337) because `what-changed` decides whether GitHub skips the checks and `merge` decides whether code reaches main, so one wrong rule in either could silently skip every check or merge red code.

**shellcheck** runs in the Checks on every shell script the repository keeps, named `.sh` or with a first line that runs bash or sh, installed from the lock files as shellcheck-py. A finding is fixed, or silenced on its line with a mark that names the rule and says why, as for the other linters.

## Ports and their fakes

Tests fake only what lies outside the program under test: the outside systems, and at the Front desk's seam a session's GPU, which is another program. Each outside system has exactly one port, declared in the module that owns it, and beside it sit up to three things: its adapter, which talks to the actual system for the live app; at most one fake, which gives made-up answers from a short, readable script, for tests; and at most one Replay, which plays back answers the real system once gave, for the Bench. Renting's RunPod port, with its adapter and fake beside it, was built first and is the model the others follow. Time is one of these systems: its port is the shared clock, with the stepped clock as its fake. The stepped clock alone is kept in a module named `stepped`, not `fake`, because it is also how the Played table and the Bench run, not only a stand-in for tests: the Played table plays every session on it, so the running Bench may load it while it loads no `fake` (spec #646). A fake is exercised by the seam tests and has no tests of its own.

A port's fake lives in a module of its own beside the port, named `fake`, and a test imports it from there. The interface of the module owning the port offers the port, its definitions and what the rest of the app uses, never the fake: Renting offers neither the fake RunPod nor the fake Session GPUs, and the shared clock doesn't offer the stepped clock. A check holds it: neither the Front desk's program nor a session's GPU's, as deployed, loads a module named `fake`. An interface that offered its fake loaded it with everything else, so the Front desk, deployed for the Host, once carried the fake RunPod, the fake Session GPUs and the stepped clock: test code in the live program. Importing a fake from its own module keeps one place to look for it.

No interface offers a fake. The Bench's once offered the Home shelf's, while the Home shelf's port lived in the Bench (#369). Since Group voices keeps its Group's file on the Home shelf too, the one port sits below both, with its adapter and its one fake beside it, and the Bench's test imports the fake from its own module (spec #470).

An outside system whose answers depend on the code being scored, such as the translator, which is asked about whatever speech that code hears, has no Replay: the Bench calls it live, which also shows any drift of its fake. Such a system's fake follows one fixed rule, plainly not the real system's answer, and is not made to act like the real system (spec #470).

A fake could drift from the real system it stands in for. RunPod and Stripe's test mode are used for real while the app is built, and remaking Recorded hearings, which rents real GPUs and runs the real models, checks the real RunPod connection and models end to end, so drift shows there. That includes the fake Listener's streaming lag, which a remake measures on the real models.

We chose kept tests because keeping none left a refactor with nothing kept to show it changed no behaviour, and agents refactor often. The worry behind keeping none still holds: in the earlier build, kept tests and their fakes grew with every change until they cost more than they returned. Seams only, one test per behaviour, fakes for outside systems alone, one port per system with its adapters in one place, the design winning over a test, and the Slow line are each aimed at one way that growth happened.

## Considered options

- **No kept tests, each change checked by tests left uncommitted.** Replaced. A refactor had nothing kept to show it changed no behaviour.
- **Many small tests of each module's inside, such as the Bench's scorer or staleness rule alone.** Rejected. They break whenever an inside changes while nothing a caller relies on has.
- **A mocking library.** Rejected. A hand-written fake at the real port is one of the port's own adapters, while mocks replace whatever a test happens to call.
- **Each fake kept wherever its first user needed it, inside the Bench or beside a test.** Rejected. An agent looking for the fake of a system had no single place to look, and built a second copy instead.
- **One fake per system serving both tests and the Bench.** Rejected. Tests would hand-write recorded answers, and would break whenever a model build changed.
- **A few tests beside each fake, checking it keeps the real system's promises.** Rejected. They catch a drifting fake, but each is one more place for agents to add tests, and the owner's first concern is a suite that only grows. The real systems check drift instead, in remaking Recorded hearings.
- **No kept tests of the Bench.** Rejected by the owner. Its money rules would be checked only by hand, on real rentals.
- **Testing the Bench through the session's seam.** Rejected. A session's seam knows nothing of Test clip sets, rentals or results files, which are what the Bench promises.
- **No tests of the tooling.** Rejected by the owner. It was the riskiest untested code in the repository.
- **Rewriting the scripts in Python, to test their insides.** Rejected. Their callers, the push gate and GitHub's workflows, run them as commands before any library is installed, and tests enter at a program's outer edge.
- **A fake `gh` that prints each answer already filtered.** Rejected. The `--jq` filters in `merge`, which decide green from red, would go untested.
- **Settings in `merge` to shorten its waits for tests.** Rejected. A fake `sleep` fakes the clock as the stepped clock does elsewhere, and leaves `merge` as it runs.
- **Keep offering the fakes through the interfaces, and leave the fake modules out of the Front desk's image.** Rejected. The Front desk would fail to start, as its interfaces import them, and an image list is easy to get wrong with no check to say so.
- **Load each fake through the interface only when asked.** Not taken. It keeps the fakes out of the deployed program, but adds a loader to every interface for what a test import already does.

## Consequences

- Each new seam's test file is kept under the suite's Slow line, which is not raised for it.
- Most of `merge`'s promises beyond a green merge and a red check are not tested, left for the owner to weigh against the Slow line: no check starting; a branch behind main brought up to date, and a conflict doing so; the Checks and the Tests both switched off (#360), or only one of them; waiting until each switched-on workflow has a run, so one finishing first doesn't end the wait; a draft or a pull request not open; refusing after an hour of checks still running (with every call to the fake `gh` a new program, the 240 asks of that hour take about 20 seconds); waiting again when main moves during the wait; starting over when someone pushes to the branch during the wait; and refusing when GitHub stops answering, when it doesn't show the updated branch within a minute, when it won't merge, or when the pull request can't be read.
- The push gate is not tested through the tooling's seam; shellcheck alone checks it.
