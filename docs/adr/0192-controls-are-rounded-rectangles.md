# 192. Controls are rounded rectangles

**Status:** Accepted for spec #1079, built for #1081, written for #1089. It settles the shape of ADR 189's direction B.

Every control on the Phone page (main, quiet and danger buttons, a text field, the start-up bar) is one shape: a rectangle the button's height tall with 12px corners. A surface that holds controls (a card, a list, a panel, the open menu) is rounder by exactly the gap inside it, 24px, so the edges run parallel. Two shapes a reader already knows keep iPhone's own: the round menu button and the switch. A Bubble is a line of chat, not a surface, and keeps its own corners.

We chose this because the owner compared two shape families on a phone in the #1080 prototype, capsules (A) and rounded rectangles (B), and picked rounded rectangles. Its mockups are `phone_page/prototype_places/language.html` on the never-merged branch `prototype/1080-places`, commit `9b31ef7`.

## Considered options

- **Capsules: fully round ends on every control.** Rejected by the owner, comparing both side by side on a phone at the #1080 review.
- **Each control its own corner.** Rejected: that is how the page drifted before ADR 189.
