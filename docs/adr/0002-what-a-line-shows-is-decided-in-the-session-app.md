# 2. How Saved lines, Live lines and Bubbles look is decided in the Session app

**Status:** Today's approach, open to change by a new ADR (ADR 61).

The Session app decides how each Saved line, Live line and Bubble is shown: who said it, with what name and colour, which script it is written in, its text in each Spoken language, and whether that text is still being translated. Phones draw what they are sent. They work out only what depends on one reader's own choices, such as whose speech they follow, which language they read and where they have scrolled. The rules for how something reads then live in one place, so two Phones, or a Phone and the Session app, can't disagree.
