---
name: design-review
description: Judge how named Screens look against the written design standards, with the judging drawn on each Screen's picture. Use after changing how a Screen looks, before opening the pull request, or when the user asks for a design review of a Screen.
---

One fresh agent, the **reviewer**, judges each named Screen as it stands now and marks its judging on a picture of it. You name the Screens, start the reviewer, pass on what it finds and see each finding settled.

This skill holds how to judge and report. The repository holds the rules, `DESIGN_STANDARDS.md`; its words, `GLOSSARY.md`; and how its Screens are pictured, measured and marked, `docs/agents/design-review.md`.

## 1. Settle what is judged, and by what

Take the Screens the user named, or those your change altered. For a change to what a tap does, take the Screen before the tap and the one after it. If any of the three documents above is missing, stop and say which: there is nothing to judge by.

## 2. Draw

Picture and measure the Screens as `docs/agents/design-review.md` says. If it refuses a name, stop and pass on what it said, with the nearest real names: a Screen that wasn't drawn wasn't reviewed.

Done when every Screen named has a picture and its measurements.

## 3. Start the reviewer

Start one new agent, which has none of this conversation, for all the Screens. Give it this and nothing more, as anything you add about the design sways it:

> Follow `<absolute path of this skill's folder>/REVIEWER.md`. The repository is `<absolute path of its root>`. The Screens: `<for each, its name, the Screen a tap opens it from if that one is here too, and the absolute paths of its picture, its measurements and where its marks go>`.

The review is done when the reviewer's report arrives. Until then, go on with other work or end your turn.

If you can't start an agent, stop and say so: you know what the design was meant to be, so your own judging doesn't stand in for the reviewer's.

## 4. Check the marked pictures

Look at every marked picture. Each Screen named has one, and its captions read clearly. Where one falls short, draw that Screen again and give the new review to a new reviewer, who then starts from the Screen alone. Drop whatever the reviewer reported that isn't in orange on the picture under a rule's title, and leave the rest of its judging as it gave it.

## 5. Report

For each Screen, in this order:

- its name, and its marked picture: its path, or the picture itself where the reader can't open paths
- **Follows the standards**, which is a complete answer; or each finding: the rule's title, with its ★ if it has one, and what is wrong

End with the Screens reviewed, by name, and that each was judged as it opens, so what lies further down a long one wasn't seen.

The reader judges by feel: say where things stand in plain words, such as "a little left of the cards above it", and give your own view of a finding, if you have one, apart from the reviewer's.

## 6. Settle each finding

When the user asked only for a review, stop at the report. When the review is of your own change, settle every finding before you open the pull request, those older than your change too, as the reviewer can't tell them apart:

- **You agree with it:** fix it, then review that Screen again from step 2.
- **You agree, but won't fix it here:** a ★ rule's goes to the user, with its marked picture, for them to decide. Any other's goes in the pull request: which rule stays broken, where, and why.
- **You disagree with it:** it goes to the user with its marked picture and your reason. They decide.

The review is advice: a finding still waiting for an answer holds up neither the pull request nor its merge. Say in the pull request which are waiting.

When the user corrects the reviewer, or finds something it passed, ask whether that should always hold. If so, write it into `DESIGN_STANDARDS.md`; the reviewer judges only by what is there.

Done when every finding is fixed, with the user, or in the pull request.
