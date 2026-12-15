# 173. Watching shows the real Phone page

Watching shows each Phone as the real Phone page showed it, never a copy: it gives the Phone page what that Phone was sent, and the Phone page works out and draws its screen at any second. Watching uses the Phone page only through its one doorway, `phone_page/src/shown_elsewhere.ts`, which holds the screens shown, the screen drawing and the message types, and nothing else. How a Phone joins, highlights a corrected Bubble or lays out its screen stays inside the Phone page.

We chose this so what Watching shows is what a person saw, and a change to how the Phone page looks shows in Watching with no second change. The alternative, Watching drawing Bubbles of its own, would drift from the app unseen. The cost is that Watching, part of the Bench, reaches into the Phone page, which ADR 102 layers below it, though only through that one file.
