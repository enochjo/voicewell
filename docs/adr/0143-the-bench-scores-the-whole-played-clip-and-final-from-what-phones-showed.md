# 143. The Bench scores the whole played clip, and Final from what Phones showed

**Status:** Today's approach, open to change by a new ADR (ADR 101). **Absorbs** ADR 142's definition of speed and its account of what is scored, from spec #381. It fills in, for Final, what ADR 100 left open: "How the Bench measures them is open". ADR 100 itself is unchanged. Spec #400 put Live lines on Phones, which Stand-in Phones record, and measures First shown, Final and Erasure from them, and voice changes from the Saved lines' voices they showed. ADR 144 (spec #433) retired Real moves and comparing with main, so no Measure is marked as a move.

## What is scored

The Bench scores a Test clip as it was played through a whole session, Stand-in Phones and all (ADR 140): the Saved lines as the Session app saved them, and what each Stand-in Phone showed and when, on the session's clock.

- **The words are scored on the Saved lines**, the lasting record ADR 100 judges the goal on: the headline, tcpWER, and the numbers beside it, as ADR 142 says.
- **First shown, Final, Erasure and voice changes are scored on what the Phones showed**, Live lines included, since ADR 100 judges its limits on what a reader sees moment by moment.

Each Stand-in Phone shows its lines as a Phone page does, by the one rule the Phone link defines for both (ADR 111), and records what it showed and from when: every Saved line and every Live line, each Live line with its final words and those that may still change, and the Live line each Saved line replaced. It looks at what has arrived at each of its sends, every tenth of a second, so a line counts as shown from the Phone's first look after it arrives.

Live lines are shown on Phones (ADR 121), recorded, and scored for First shown, Final and Erasure. A translated run (spec #470) also scores the reader's First shown, Final and Erasure on the translated words its Bubbles showed, grey spoken words left out, against ADR 100's limits for the reader. With no Answer key in the Reading language, a translated word is timed against the spoken word at the same place in its sentence, from the end of its saying as its Saved line has it, as Average Lagging does; its Erasure is over the translated words the Bubbles end with.

## First shown and Final

**First shown** is how long after a word is spoken a reader first sees it, final or not. **Final** is how long until a reader sees it as final. Both are measured for each word the headline counts as right, said by that person in the Answer key and heard as that same word in tcpWER's own alignment, from the end of the word's saying in the Answer key: First shown to the first moment any Phone at the table showed it, and Final to the first moment any showed it final. Every Phone's reader is pooled: a word is counted once, at its first showing.

A word of a Saved line is shown final in that Saved line, and in the Live line it replaced once that shows it among its final words, which are the Saved line's first words, in order. It is shown at all wherever it is shown final, and wherever its Live line shows the same word in its place among the words that may still change. A word shown there and then changed to another is not the word kept, so its First shown waits until the word kept is shown. So a word shown as one that may still change, then final, counts its First shown from the first showing and its Final from the first showing as final.

Each is reported as two Measures, the typical, the median, and the slowest, the slowest one word in ten (the 90th percentile), each per Test clip and averaged over a Scenario's clips: **First shown typical**, **First shown slowest**, **Final typical** and **Final slowest**. All four are held to ADR 100's limits for hearing, 1 s for First shown and 3 s for Final, which the Summary shows them beside, as it shows cost beside its $1.

Both take in everything between a word's end and a reader on the table: the Hearing grid's window (ADR 121), waiting for the Grid run that makes it final, sending the line, and the Phone's next look. It leaves out the GPU's own working time: a Recorded hearing replays on the stepped clock, where hearing takes no time, and that time is the live replay's (ADR 140).

Every right word has a First shown and a Final, as every Saved line is shown. As a clip ends, its Stand-in Phones stop recording but stay at the table until hearing has finished, the session having sent its last Saved line, so a line saved only then, at the end of a clip whose last words have no pause after them before it ends, is shown then too. A Phone that leaves earlier, as its Simulated Phone says, leaves for good; the Bench's tables have none.

## Erasure

**Erasure** is how much of what a reader saw was later taken back: the words a Phone showed and later lost, divided by the words the clip's Saved lines end with, its final words. 0 means nothing shown was ever taken back. It is the re-translation papers' normalized erasure (`docs/research/changing-text-already-shown.md`), which ADR 100's limit, under 0.2, comes from, counted over the whole page a reader reads rather than one line.

A Phone's reader reads every word it shows, line after line in the order shown, Live lines' and Saved lines' alike. Each time what the Phone shows changes, the words it showed before that the most words kept in order in what it shows now (their longest common subsequence) leave out are lost. So a word that may still change and is replaced by another is lost; a word that only becomes final is not, nor one whose Live line gives way to a Saved line with the same words, nor one moved down by another person's line shown above it; a Live line that ends with words loses them.

Every Phone is sent each line at once, so Phones differ only by when they look or join, and a Phone that looks less often or joins later sees fewer words taken back. A clip's lost words are the most any one Phone lost. Erasure is one Measure, per Test clip and averaged over a Scenario's clips, with the words lost and the final words beside it in the results file. It is shown beside its limit, marked passed or broken for each Scenario, as cost is (ADR 140). A clip with no Saved line has no Erasure.

## Voice changes

When two Temporary voices are joined, Saved lines already shown change voice (ADR 121). ADR 100 asks how often a name changes after a reader has seen it and how long until it stops, reported but not limited. A Phone's reader sees a Saved line's voice change each time the Phone shows the line, known by its id, in another voice than it last showed it in; a line whose voice changes twice between two looks is seen to change once, and a line saved after its voices were joined, never shown in the other voice, doesn't change. **Voice changes** is how many such changes a clip's Phones showed, per 100 of its Saved lines; **the last voice change** is the longest wait, in seconds, from when a Phone first showed a Saved line to when it last showed its voice change. As with Erasure, every Phone is sent each change at once, so a clip's count is the most any one Phone showed, and its wait the longest any showed. Both are per Test clip and averaged over a Scenario's clips, with the changes and the Saved lines beside them in the results file; a clip with no Saved line has no voice changes, and one whose lines never changed voice has no last voice change. Neither is held to a limit: both are shown among the numbers beside the headline.

They are read from what each Stand-in Phone recorded, as every other speed and steadiness Measure is, so no separate record of joins is kept: the Session app's record of a change would be what was sent, not what a reader saw, and would need its own care to match a Phone's looks.

## Considered options

- **The Transcript's own stamp of when a word became final, the old speed.** Replaced. It measured the window's delay, not when a reader saw the word: a line still waits for a pause after its words are final, then has to be sent, and a change to either moved what readers saw without moving the stamp.
- **Each Phone's reader scored on their own, then averaged.** Rejected. Every Phone is sent each line at once, so Phones differ only by when they next look or when they joined, and a Phone joining late would count every earlier line as slow. The first showing is when the line reached the table.
- **Final of a line's last word only.** Rejected. Every word's reader waits, and a long line's first words wait longest.
- **A word's First shown from whatever its Live line first showed in its place.** Rejected: a word that may still change and then changes to another is a different word to the reader, and counting it would reward guessing early. What was taken back is Erasure's to count.
- **Final from Saved lines alone, as before Live lines.** Replaced: a Live line shows words final before their line is saved, and a reader sees them then.
- **The slowest single word.** Rejected for the slowest one word in ten: a single word rests on one moment of one clip, and would move by luck.
- **Phones leaving as the clip ends, before hearing finishes.** Rejected: the lines saved after they left were never shown, so their words had no Final, and those are the slowest, which biased Final low.
- **A Phone that leaves by its script also staying, without recording, until hearing finishes.** Rejected for now: the session tests rely on a Phone that leaves being sent nothing more, and the Bench's tables have no Phone that leaves early.

- **Erasure line by line, following each Live line to the Saved line that replaced it.** Rejected: when a Live line ends and its words come back at once in a Saved line of a new Live line, as the Session app may do, the reader saw nothing taken back, but the line's words would count as lost.
- **Erasure as the re-translation papers count it, the words after the first change, over the whole page.** Rejected: a page holds several lines, two people's Live lines among them, so a change in one line would count every word of the lines after it as lost.
- **A record of each voice change kept by the Session app for the Bench.** Rejected (spec #400): every change reaches every Stand-in Phone, which records it with when it showed it, so a second record would only repeat it, from the sending end rather than the reader's.
- **The last voice change timed from when the line was said.** Rejected: a reader is troubled by a change only once they have seen the line, so the wait runs from its first showing.
- **Erasure pooled over Phones, or each Phone's averaged.** Rejected: pooling would count one word lost on every Phone once per Phone, and averaging would lower it for a Phone that joined late. The most any reader lost is what a reader at the table who saw everything saw.

## Consequences

- A change that makes lines reach Phones sooner, or later, now moves First shown and Final, even when the Transcript is unchanged.
- Erasure was 0 by assumption until Live lines were shown; it is now measured, so results files from before it hold no Erasure.
- How a Stand-in Phone shows lines must stay the Phone page's, or Final measures a page nobody uses; the Phone link defines it once for both (ADR 111).
