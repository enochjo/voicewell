# 14. Bubbles are made of Saved lines and end where speech naturally ends

**Status:** Fixed by the owner (ADR 61).

A Bubble is one Temporary voice's Saved lines in a row, cleaned and translated as one piece. Translation starts when a Saved line is saved; a Live line is not cleaned or translated. The translator says where a Bubble may end in the calls it already makes, and is told who spoke by code rather than by name. Saved lines are not re-cut to fit a Bubble, since Temporary voices learn from them as cut. Someone's short words while another person talks are a Bubble of their own and don't end the other person's. Once shown, a Bubble's text is only added to, apart from the punctuation where two Saved lines meet. Cleanup and translation are slow outside work and never hold up the live session. A call that runs long times out and the session moves on without it: its Saved lines stay shown as heard, and they go with that Bubble's next call if it has one. Nothing is tried again on its own.

Someone talking without a pause still has their speech cut into Saved lines at a longest line length, because a Live line is shown without a name and isn't translated. Readers wait for the Saved line to see who is talking and to read it in their own language. The longest line length bounds that wait. It is a setting, tuned for readers on the Bench, and no longer depends on the speech model's window, since a Saved line's words are stitched from many Grid runs (ADR 13).

## Considered options

- **Translating each Saved line alone, with more context.** Rejected: the first half of a sentence is translated before the rest is heard.
- **The translator re-cutting Saved lines where speech naturally ends.** Rejected: Temporary voices learn from Saved lines as cut, so moving their edges afterwards changes them.
- **Translating a Live line while it is spoken.** Tried and removed. A sentence's full translation arrives at about the same time either way, since its end can't be translated before it's said, and in a verb-final language such as Korean the early part often lacks the point. A Live line's speaker is an early guess, so translated text sometimes jumped from one person's Bubble to another's when it was saved. Readers of the speaker's own language see the Live line's words either way.

## Consequences

- A long unbroken stretch of speech reaches readers as several Saved lines in one Bubble, so its translation starts before the speaker pauses.
- Bubbles aren't always in spoken order on screen. An open Bubble keeps growing above someone else's short words said after it began.
