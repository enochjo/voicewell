# Coding standards

What a machine can check is held by `scripts/lint`, which says how to mend what it refuses, and isn't repeated here. These are the calls that only a reader can make.

**Words.** A **module** hides a job behind its **interface**, which is all a caller must know to use it. A **program** is a whole with an interface of its own, such as the Front desk, a session, the Benchmark or a command. Product concepts use the words of `GLOSSARY.md`.

**1. Keep each design decision in one module.** A rule of the product, a format or a layout that two modules know must be changed in both, and one gets forgotten. Split code by what it knows, not by the order its steps run in.
*Breach:* one rule worked out in two modules, each in its own way; two places that each keep the same changing fact, with code to bring them back in step.

**2. Make modules deep.** A module does a whole job behind a small interface, so a reader learns little to use much. Merge one that shows about as much as it hides into the module that uses it.
*Breach:* a new module with one caller and little inside; a value handed through functions that don't use it; a call the caller must remember to make last.

**3. Pull complexity downwards.** A module settles its own hard cases, because a case left to callers is settled again by each of them, differently.
*Breach:* an input whose right value only the module knows; callers told of a trouble that the module could have settled.

**4. Handle only the cases that happen.** Every special case is one more path to read and to break. Add a guard, fallback or re-check only when a person would see, hear, lose or pay something without it, and say what in the pull request. First try to shape the code so that the case can't arise.
*Breach:* a branch for a situation nobody has met; a value checked again after the module that owns it checked it.

**5. Define errors out of existence.** The fewer failures an interface has, the less every caller must handle. In order of preference: make the ask succeed when its goal already holds; recover inside the module; catch at one place, at the top of the request or task; raise, only when the caller can act on it.
*Breach:* a failure whose callers only log it or pass it on; an answer that looks right when something failed.

**6. Give what goes together one name.** Lint finds two yes-or-no fields in one record, but not every state in disguise. Ask which combinations of a record's fields can't happen, and shape it so that they can't be written.
*Breach:* a field that means something only when another is set; an empty text or a zero that stands for "none".

**7. Test what a person or caller would notice.** Such a test fails when a promise breaks, and keeps passing when only the inside changes. Give each behaviour one test, with its expected answers written out by hand. See a new test fail before you count on it, and say in the pull request how you did. Money and rented GPUs always keep their tests. What the Benchmark measures is left to it.
*Breach:* a test that checks which calls were made; a second test of a behaviour that has one; an answer worked out the way the code does.

**8. Do the same thing the same way.** A reader who has seen one then knows them all. A better way replaces the old one everywhere, or isn't brought in.
*Breach:* a second way to name, retry, wait or report a failure beside the one the code has.

**9. Work out what follows in one place.** A handler changes what is known. Who must then be told, and what must then be asked, is worked out once from what is known, for every handler alike (ADR 217).
*Breach:* a handler that lists by itself who must be told or asked.

**10. Use a token for the job it names.** Lint keeps a corner's token to corners, but can't tell one colour's or one gap's job from another's. A job with no token gets a new one.
*Breach:* a token borrowed because its value happens to match.

## Where these come from

1 to 5 and 8: Ousterhout, *A Philosophy of Software Design*; 1 also Parnas on information hiding, and 4 Beck and Fowler on YAGNI. 6: Minsky. 7: *Software Engineering at Google*, ch. 12, and Beck, *Test Desiderata*. 9: Bernhardt.
