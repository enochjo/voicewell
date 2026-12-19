# 190. The menu button is the reader's to place

**Status:** Accepted for spec #1079, built for #1082, written for #1089. It replaces ADR 175, keeping its "something tapped grows out of what was tapped" and "closing is where it opened".

Every place of the Phone page, not only the session, has the same one menu button. It is round, ringed green while the mic is on, and floats over the page, taking no strip of its own. The reader can drag it anywhere; let go, it docks to the nearer side edge with a short spring, like iPhone's AssistiveTouch, inside the safe area and the margin, so never in the clock area or on the home-swipe bar. Its place is the reader's: kept on the phone, the same on every place and on later visits. On a phone that kept none, it starts on the right, two-thirds of the way down, where a thumb finds it.

Tapped, it grows into its menu as one shape, keeping its curve, ring and shadow, toward the middle of the screen: sideways from the edge it is docked at, and up or down toward the larger room. Its ✕ stays where the button was, on the row with the menu's title, which stays pinned while the rows scroll. Opening uses the spring; closing snaps straight back into the button, solid, with no overshoot and no fade. Something tapped grows out of what was tapped: the menu from its button, the naming card from its Bubble, the Group and I speak choices from their rows on Start.

The menu's rows depend on the place. In a session, the session's rows come first (I speak, Mic, Invite people, Become a member for a Guest, End session for the Host), then the Account's rows (Credits, Buy Credits, Receipts, Refund, Sign out, Delete Account) once signed in. While the session is starting, it offers Invite people, and End session for the Host. On Start and Ended, it shows the Account's rows only; where there are none, as on signed-out Start, You're invited or a Guest's Ended, it shows one calm line. Guests get Invite people too, opening the same Invite card as the Host's.

We chose this because the owner, prototyping the session screen (#1063, #1080), wanted a button that never covers what the reader is reading, and a fixed button at the top right can't be moved off it; a menu that always opens down and left only fits from that corner. A button the reader moves never covers what they are reading, docking keeps it off the middle of the captions, and opening toward the middle always fits.

## Considered options

- **A button fixed at the top right (ADR 175).** We built this and dropped it: it sat over the newest captions' corner, and the reader could not move it out of the way.
- **A strip or bar of controls at the top or bottom.** Rejected, as in ADR 175: it takes room from the captions on every place.
- **A sheet sliding up from the bottom** (the deleted ADR 52). Rejected, as in ADR 175: it covers more of the captions and appears far from what was tapped.
- **Closing with the same spring as opening.** Rejected at the #1080 review: a spring that overshoots on the way back reads as a bounce, not as the menu going home.

## Consequences

- Each new pop-up still decides what it grows from; there is no single pop-up pattern.
- The menu must fit wherever the button is, so its width and height are capped by the screen less the margin, and its rows scroll under its pinned title.
