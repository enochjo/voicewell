# Coding standards

What a reviewer checks by judgment. What a Static check wholly holds isn't here: `scripts/check` says the rule and the fix when it fails.

Read the whole change for the **Must fix** rules first. A change that breaks one doesn't merge. A change that breaks a **Fix or explain** rule is fixed, or its pull request says why not. Report a breach only where you can point to the line.

Write each breach you find in the pull request. If an earlier one lists the same kind, add "Found before: #N". The owner then has it made into a check.

**Words.** A **module** hides a job behind its **interface**, which is all a caller must know to use it. A **port** is the interface to one outside system, such as Stripe or the clock. Its **adapter** reaches the real system, its **fake** stands in for it in tests, and its **Replay** answers from what the real one once said, for the Benchmark. A **program** is a whole with an interface of its own, such as the Front desk, a session, the Benchmark, a JS package, a command or a script; the modules inside one aren't programs. Product concepts use the words of `GLOSSARY.md`.

## Must fix

**1. Keep each design decision in one module.** A format, a rule of the product or a stored layout that two modules know must be changed in both, and one gets forgotten. Split code by what it knows, not by the order its steps run in. The same goes for a fact that changes while the app runs: one place keeps it, and everything else asks for it or is told. For example, only the Front desk keeps how far a session has got, and the Phone page asks. The one exception is the Config, which gathers every Hyperparameter (ADR 182).
*Breach:* the same message shape or rule written in two modules; a constant that must be kept equal to another; two places that each keep the same changing fact, with code to bring them back in step.

**2. Make modules deep.** A module does a whole job behind a small interface, so a reader learns little to use much. Merge one that shows about as much as it hides into the module that uses it. Offer a name because callers need the job, never so that a test can reach it.
*Breach:* a function or class that only passes its call on; a new module with one caller and little inside; a value handed through functions that don't use it; a call the caller must remember to make last.

**3. Pull complexity downwards.** A module settles its own hard cases, because a case left to callers is settled again by each of them, differently. Prefer a required input, or two functions, to an optional input that changes what a function does.
*Breach:* an option whose right value only the module knows; two callers handling one call's result the same way.

**4. Handle only the cases that happen.** Every special case is one more path to read and to break. Add a guard, fallback or re-check only when a person would see, hear, lose or pay something without it, and say what in the pull request. First try to shape the code so that the case can't arise.
*Breach:* a branch for a situation nobody has met; a value checked again after the module that owns it checked it; a test of an edge case that a better shape would remove.

**5. Define errors out of existence.** The fewer failures an interface has, the less every caller must handle. In order of preference: make the ask succeed when its goal already holds; recover inside the module; catch at one place, at the top of the request or task; raise, only when the caller can act on it. Assert what correct code can't reach. Whoever starts a task keeps hold of it, so its failure isn't lost.
*Breach:* a failure whose callers only log it or pass it on; the same handler around one call in several places; a default that hides a failure.

**6. Test what a person or caller would notice.** Such a test fails when a promise breaks, and keeps passing when only the inside changes. Give each behaviour one test, named as a short sentence that says it, with its expected answers written out by hand. See a new test fail before you count on it, and say in the pull request how you did. Money and rented GPUs always keep their tests. What the Benchmark measures is left to it.
*Breach:* a test that passes when nothing was measured; one that checks which calls were made, or exact wording; a second test of a behaviour that has one; an answer worked out the way the code does.

**7. Put a file in the narrowest folder that holds everything that uses it.** Its path then tells a reader what a change to it can reach. Name the folder for its job. Move a file to a shared folder only once a second user exists (ADR 195).
*Breach:* a new file added to a folder that already holds several jobs, when it belongs to only one of them; a folder made for a single file; a folder whose name says nothing its parent's didn't.

## Fix or explain

**8. Make illegal states impossible to write.** What the types refuse needs no check and no test. Name every option of a fixed set, with no catch-all.
*Breach:* two flags that must change together; a field that means something only when another is set; state read back from words shown to a person.

**9. Do the same thing the same way.** A reader who has seen one then knows them all. A better way replaces the old one everywhere, or isn't brought in.
*Breach:* a second way to name, retry, wait or report a failure beside the one the code has.

**10. Hand outside systems in.** A `main` or the Benchmark gives each module its ports, so that a fake or a Replay can take a real system's place. A port has one adapter and at most one fake, beside it in the module that owns it. Fake only what lies outside the program under test.
*Breach:* a module that builds its own adapter, or falls back to the real one; code that asks which adapter it was given.

**11. Decide in a functional core, and act in a thin shell.** On the Phone page, pure code turns messages and taps into what to show and do, and the views only draw it and report taps. Rules in pure code can be read and tested without a browser.
*Breach:* a view that decides what to ask for, or when.

**12. Write comments for what the code can't say.** An interface comment says what callers may rely on, and when it fails, never how it works. An inside comment says why, in a line. A tuned number says how it was measured, or that it was guessed. If a promise can't be short, reshape the module. A change in behaviour changes its comment too.
*Breach:* a comment that retells the code, repeats a constant's value or is no longer true.

**13. Use a token for the job it names.** A value in the Phone page's look comes from the token in `phone_page/page/src/look/tokens.css` named for that job, so that changing one job changes only that job. A job with no token gets a new one. Google's sign-in button keeps Google's own look.
*Breach:* a token borrowed because its value happens to match.

**14. Test a program through its interface, in one file beside it.** Its tests then show how it is used, and its inside stays free to change. Group each feature's tests together. Code kept for tests that isn't a fake is a program of its own (ADR 193).
*Breach:* a test filed with another program's; a name made public only for a test.

**15. Fix breaches, never list them.** A list of known breaches only grows. The exception is one the owner has accepted, listed beside its check with the reason.
*Breach:* a list of failures to be fixed later.

## Where these come from

Rules 1 to 5, 9 and 12: Ousterhout, *A Philosophy of Software Design*; 1 and 7 also Parnas on information hiding, and 4 Beck and Fowler on YAGNI. Rules 6, 10 and 14: *Software Engineering at Google*, ch. 12 and 13; Beck, *Test Desiderata*; Cockburn, ports and adapters. Rule 8: Minsky. Rule 11: Bernhardt.
