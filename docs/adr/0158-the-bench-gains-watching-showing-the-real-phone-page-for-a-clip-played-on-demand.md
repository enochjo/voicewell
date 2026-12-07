# 158. The Bench gains Watching, showing the real Phone page for a clip played on demand

**Status:** Today's approach, open to change by a new ADR (ADR 103).

**Changed by:** ADR 159, which superseded "A clip is played on demand, never read back" and "Played as a run plays it": Watching now shows the newest Bench run's saved screens, and plays nothing.

**Changes:** ADR 102's "the Bench is its scoreboard only, without the live replay": the Bench now also shows what a Phone page showed during a Test clip (spec #615).

A score can't say whether the product is pleasant to read along with. So the Bench gains **Watching**, run as `scripts/bench watch`. It serves one page on the Mac alone and opens it in the browser. The page lists the Quick look's Test clips by Scenario; picking one plays it there and then, through this checkout's code, exactly as a Bench run plays it, then plays a Phone's Recording beside that Phone's screen, fed each message its Stand-in Phone received at the moment it arrived. Dragging to a moment rebuilds the screen from the start up to it.

**The screen is the real Phone page.** The page draws the Phone page's own session view from the Phone page's own pure piece, fed the very messages the session sent. A lookalike would drift from the product; this one shows the product as it is in the checkout and improves as the product does.

**A clip is played on demand, never read back.** Watching plays the clip each time it is picked, so what is shown is never older than the code, nothing is saved, and ADR 144's "the Bench never reads a Report back" holds. It replays Recorded hearings and never rents a GPU; a clip without a usable one stops with a Bench run's own message, naming `scripts/bench remake-hearings`. It honours `--candidate` and takes turns with Bench runs on the Mac.

**Played as a run plays it.** A Bench run plays its clips in order as one Group, so a clip's Voice names can depend on the clips before it (ADR 144). Watching plays the Quick look's clips before the chosen one first, unwatched, so the chosen clip plays as it does in a run, at the cost of a longer wait for later clips (about 20 seconds each on the Mac).

**Where it lives.** Watching is a Bench folder, `watching/`, beside `report` above `scoring` in ADR 156's one-way order. Its page is TypeScript, the second after the Phone page (ADR 110), and sits in that folder's `page/`. It is built by `scripts/bench watch`, by a build of its own, never by the Phone page's, so it never ships with the Front desk. The Phone page offers its session view as a component both pages draw.

We chose this because the owner wants to judge the feel of a score, now and as the product changes, without a real session in a room.

## Considered options

- **A lookalike screen drawn by the Bench.** Rejected: it drifts from the product and shows a page nobody uses.
- **Saving what each run showed and watching it later.** Rejected: it shows older code than the checkout's, keeps files, and reads a run back, against ADR 144.
- **Playing the chosen clip alone, with an empty Group.** Rejected: its Voice names, and so what it shows, could differ from a Bench run's.
- **Building the Watching page with the Phone page.** Rejected: it would ship with the Front desk.
