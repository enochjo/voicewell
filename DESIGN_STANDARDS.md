# Design standards

The rules a change to the Phone page's look is held to at review. Each names its source and ends with how it is held: *checked* when a check fails on a breach, naming the rule, and the rule names each Static check that holds it by its id in `scripts/check`; *judged* when only review can tell. A reviewer never accepts a breach of a ★ rule.

## Look

★ **Every visual value is a named token.** Every colour, text size, spacing step, corner, shadow and timing is written once, as a named token in `phone_page/page/src/tokens.css`, and used by name everywhere else. A value no token holds becomes a new token. Google's sign-in button alone keeps Google's own look, as Google's rules ask and people recognise it, though it still follows the phone's light or dark setting. *Raw values checked (`look-tokens`, `js-lint`); which token judged.*

★ **No words are ever cut off.** Every word shows whole: nothing ends in "…", and nothing is clipped by what holds it, the screen's edge, or what floats or sits over it. What doesn't fit on a line wraps; what doesn't fit on the screen scrolls. The floating menu button alone may cover words for a moment: it stays free to drag anywhere, so a reader moves it off them. Where it first sits, it covers nothing a person must read or scan. *Ellipses checked (`js-lint`), and clipping by the drawing test; covering judged.*

★ **Space comes from one scale, and shows what belongs together.** Every gap is a step of one fixed scale, and the gap between groups is a clear step larger than the gap inside one, so the space alone shows the grouping (Refactoring UI, "Layout and spacing": start with too much white space, and use a fixed spacing scale). *Judged.*

★ **One grid per screen.** Everything on a screen lines up on the same few lines; something off them looks like a mistake (Refactoring UI, "Layout and spacing"). *Judged.*

★ **Nested corners are concentric.** A rounded shape inside another has the outer shape's corner minus the gap between them, so their edges run parallel. *Judged.*

**Same job, same look.** Two things that do the same job look and behave the same everywhere. A better look replaces the old one everywhere, or isn't brought in. Google's sign-in button is the one that looks like Google's, not like the page's. *Judged.*

## Meaning

★ **What can be tapped looks tappable** (Norman, *The Design of Everyday Things*, signifiers). A button has a shape; nothing tappable is bare words or an unmarked area, and nothing that can't be tapped looks as if it can. *Judged.*

★ **Each colour means one thing, and never alone.** A colour keeps one meaning everywhere, such as red for danger only, and everything without a meaning is neutral. What a colour says is also said by a word or mark, for readers who can't tell colours apart (WCAG 2.2, 1.4.1 "Use of Color"). *Judged.*

## Motion

★ **What opens grows from what was tapped, and closes back into it**, so a person sees where it came from and where it went (Norman, *The Design of Everyday Things*, feedback and mapping). *Judged.*

★ **Motion animates only transform and opacity.** A phone moves and fades without laying the page out again, so only these stay smooth on it (web.dev, "Stick to compositor-only properties and manage layer count"). Anything else that changes in motion, a size, colour, corner or shadow, changes by moving, scaling or fading a layer that shows it. *Checked: the drawing test's Motion report fails a film whose motion animates any other property; stylelint (`look-tokens`) keeps transitions and keyframes out of the CSS, so all motion goes through the motion module the report sees.*

## Words

★ **Short, plain and calm.** A button's label is a short verb phrase. A message says what happened and what to do, in a calm sentence, on the place the person is on, never on a screen of its own. *Judged.*

**One name per thing.** A thing is called by its glossary name wherever a person would know it, and by the same name on every screen. *Judged.*

## Icons

**One icon set, in the colour of its words.** Every icon comes from one set, drawn in the colour of the text around it. *Where icons come from checked (`js-lint`); the rest judged.*
