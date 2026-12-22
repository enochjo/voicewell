# Design standards

The rules a change to the Phone page's look is held to at review. As in `CODING_STANDARDS.md`, what a Static check or the drawing test wholly holds isn't here: it says so when it fails. Each rule names its source. A reviewer never accepts a breach of a ★ rule.

## Look

★ **Space shows what belongs together.** The gap between groups is a clear step larger than the gap inside one, so the space alone shows the grouping (Refactoring UI, "Layout and spacing": start with too much white space).

★ **One grid per screen.** Everything on a screen lines up on the same few lines, and things of the same kind share one: words in rows line up with words, icons with icons. A title starts where what it heads starts. Something off its own kind's line looks like a mistake, even where it stands on another (Refactoring UI, "Layout and spacing").

★ **Nested corners are concentric.** A rounded shape inside another has the outer shape's corner minus the gap between them, so their edges run parallel.

★ **The page fills the whole screen.** What scrolls runs on under the clock and Safari's controls, from the top of the screen to its bottom, and no blank strip or fade covers it on the way. Only a pop-up scrolls what it holds inside itself. What is pinned over it, such as the menu's button, may lie on it anywhere, and ends clear of Safari's controls. Nothing ends in a visible cut, a shadow included (the owner, 22 December 2026; ADR 190 for where Safari cuts).

**Same job, same look.** Two things that do the same job look and behave the same everywhere. A better look replaces the old one everywhere, or isn't brought in. Google's sign-in button is the one that looks like Google's, not like the page's.

## Meaning

★ **What can be tapped looks tappable** (Norman, *The Design of Everyday Things*, signifiers). A button has a shape; nothing tappable is bare words or an unmarked area, and nothing that can't be tapped looks as if it can. A dotted line under words says only that they may still change.

★ **Each colour means one thing, and never alone.** A colour keeps one meaning everywhere, such as red for danger only, and everything without a meaning is neutral. What a colour says is also said by a word or mark, for readers who can't tell colours apart (WCAG 2.2, 1.4.1 "Use of Color").

## Motion

★ **What opens grows from what was tapped, and closes back into it**, so a person sees where it came from and where it went (Norman, *The Design of Everyday Things*, feedback and mapping). On its way back it turns into what was tapped, which shows on it as its own words go.

## Words

★ **Short, plain and calm.** A button's label is a short verb phrase. A message says what happened and what to do, in a calm sentence, on the place the person is on, never on a screen of its own.

**One name per thing.** A thing is called by its glossary name wherever a person would know it, and by the same name on every screen.

## Icons

**An icon has the colour of its words.** It is drawn in the colour of the words it belongs to, those of its own row or button. One that is a button by itself belongs to no words, and the mark that ends a row is as quiet as the value beside it.
