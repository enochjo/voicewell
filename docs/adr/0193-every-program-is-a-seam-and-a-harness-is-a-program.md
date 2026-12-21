# 193. Every program is a seam, and a harness is a program

Until now the seams were a central list in `pyproject.toml`: each seam's one test file, in `tests/`, with what it could import. The rule beside it said no tests or fixtures anywhere else. That left code kept for tests with no home. The Harness that draws the Phone page grew inside the drawing test's file to 2,301 lines, and five parallel tickets that edited it conflicted. A test's imports were held by a script reading the list, apart from the tools that already hold program boundaries.

So every program's public interface is its seam. A program's tests sit in one file beside it, named for it (`test_<program>.py`, `<program>.test.ts`), and they reach every program only through its interface. Their runners find them by name, so there is no list to keep. Code kept for tests that isn't a fake is a program of its own, behind its own seam, as the Harness now is. The tools that hold program boundaries hold the rule too:

- **JS:** Biome's `noPrivateImports` takes every export as private to its own package. Another program, or a test beside one, imports only what that program marks `@public`, so each program's interface is written down in its code.
- **Python:** an import-linter contract lets a test module import only what a program offers by its own name (a package or module directly in `src/voicewell/`, a startup, a command), a port, or a fake from its own module.

A judged rule keeps this from making shallow programs: a program earns an interface by hiding more than it shows. A name is made `@public` because callers need a whole job, never just so a test can reach it.

The Harness's interface is held to that rule. It offers three jobs, each hiding the finger, the stepped clock, the Stress state's surroundings and the browser:

- **Explore** Scenes in Stress states, giving what was reached as facts: each place's words, controls and their reach, each view's cut-off words and the QR code's room, each film's Motion report, a wait for the World at each Scene's opening, where a dragged control docks, a glide caught, and which files came out the same when explored again.
- **Write the Drawing.**
- **Read a QR code** in a Shot, as a phone's camera reads it.

It used to offer a fifth call, `finished`, which a test had to make last. That showed an order without hiding a job. Now the Harness writes its timings as each phase ends, and its browser and memory are released when its process ends.

It also used to offer **Visit** a place, with a phone a test tapped, dragged and swiped by hand, and **Film a tap again**. A test holding the finger made its own gestures and clock steps, and judged the page through them. Now a test states what must hold of the facts exploring returns, and every gesture is one exploring makes. The Harness is split by job, each module beside the others in `phone_page/harness/src/`: the phone and its pages, the finger and filming, exploring, drawing, what a view shows, the darkroom, and the Drawing's files. The test of the Page as drawn sits beside the Page as `phone_page/page.drawn.test.ts`.

Moving the tests next to their programs puts Python tests inside the `voicewell` package. The Front desk's image leaves them out (`.dockerignore`), and the two contracts that keep the Played table out of deployed programs name the one test beside a startup that plays Phones with it.

We rejected these alternatives:

- **A helper folder owned by the seam,** such as `tests/harness/`. It bends the rule instead of stating it. The helpers get no interface of their own, so the test can reach anything in them, and the next helper has to argue for another exception.
- **The central seam list.** It has to be kept in step with the files by hand. It names seams by test file rather than by program, so a harness has no home. And the check that read it duplicated what Biome and import-linter already hold for programs.
