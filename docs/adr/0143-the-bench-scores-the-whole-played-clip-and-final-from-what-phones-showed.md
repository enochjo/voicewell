# 143. The Bench scores the whole played clip, and Final from what Phones showed

**Status:** Today's approach, open to change by a new ADR (ADR 101). **Absorbs** ADR 142's definition of speed and its account of what is scored, from spec #381. It fills in, for Final, what ADR 100 left open: "How the Bench measures them is open". ADR 100 itself is unchanged.

## What is scored

The Bench scores a Test clip as it was played through a whole session, Stand-in Phones and all (ADR 140): the Saved lines as the Session app saved them, and what each Stand-in Phone showed and when, on the session's clock.

- **The words are scored on the Saved lines**, the lasting record ADR 100 judges the goal on: the headline, tcpWER, and the numbers beside it, as ADR 142 says.
- **Final is scored on what the Phones showed**, since ADR 100 judges its limits on what a reader sees moment by moment.

Each Stand-in Phone shows its lines as a Phone page does, by the one rule the Phone link defines for both (ADR 111), and records what it showed and from when. It looks at what has arrived at each of its sends, every tenth of a second, so a line counts as shown from the Phone's first look after it arrives.

Bubbles are not scored: they add cleaning and translation, which have no Answer key yet (ADR 100). Live lines are not shown yet, so not scored yet.

## Final

**Final** is how long after a word is spoken a reader sees it as final. For each word the headline counts as right, said by that person in the Answer key and heard as that same word in tcpWER's own alignment, it runs from the end of the word's saying in the Answer key to the first moment any Phone at the table showed it in a Saved line. Every Phone's reader is pooled: a word is counted once, at its first showing.

It is reported as two Measures, **Final typical**, the median, and **Final slowest**, the slowest one word in ten (the 90th percentile), each per Test clip and averaged over a Scenario's clips. Both are marked Real moves or not, as the headline is (ADR 142), and both are held to ADR 100's limit for hearing, 3 s, which the Summary shows them beside, as it shows cost beside its $1. Saved lines show 2.5 to 3.2 s after the speaker's last word (`docs/research/phone-ladder.md`), so Final reads above the limit until Live lines show words sooner.

Final takes in everything between a word's end and a reader on the table: the Hearing grid's window (ADR 121), waiting for a pause to save the line, sending it, and the Phone's next look. It leaves out the GPU's own working time: a Recorded hearing replays on the stepped clock, where hearing takes no time, and that time is the live replay's (ADR 140).

Every right word has a Final, as every Saved line is shown. As a clip ends, its Stand-in Phones stop recording but stay at the table until hearing has finished, the session having sent its last Saved line, so a line saved only then, at the end of a clip whose last words have no pause after them before it ends, is shown then too. A Phone that leaves earlier, as its Simulated Phone says, leaves for good; the Bench's tables have none.

**First shown** and **Erasure** are added with Live lines, one Measure entry each. Until then, First shown is Final, and Erasure is always 0, so neither is measured.

## Considered options

- **The Transcript's own stamp of when a word became final, the old speed.** Replaced. It measured the window's delay, not when a reader saw the word: a line still waits for a pause after its words are final, then has to be sent, and a change to either moved what readers saw without moving the stamp.
- **Each Phone's reader scored on their own, then averaged.** Rejected. Every Phone is sent each line at once, so Phones differ only by when they next look or when they joined, and a Phone joining late would count every earlier line as slow. The first showing is when the line reached the table.
- **Final of a line's last word only.** Rejected. Every word's reader waits, and a long line's first words wait longest.
- **The slowest single word.** Rejected for the slowest one word in ten: a single word rests on one moment of one clip, and would move by luck.
- **Phones leaving as the clip ends, before hearing finishes.** Rejected: the lines saved after they left were never shown, so their words had no Final, and those are the slowest, which biased Final low.
- **A Phone that leaves by its script also staying, without recording, until hearing finishes.** Rejected for now: the session tests rely on a Phone that leaves being sent nothing more, and the Bench's tables have no Phone that leaves early.

## Consequences

- The Measures changed names, so every kept main result is unusable once: the next full run and the next Quick look each play main, on the Mac and free, and say why (ADR 142). The results file's layout number was raised with them.
- A change that makes lines reach Phones sooner, or later, now moves Final, even when the Transcript is unchanged.
- How a Stand-in Phone shows lines must stay the Phone page's, or Final measures a page nobody uses; the Phone link defines it once for both (ADR 111).
