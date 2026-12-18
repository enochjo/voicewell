# 186. Voices correct themselves by asking the Voice decision again

**Status:** Built for #1031 (spec #1027). It replaces ADR 185's "each Local speaker is decided once"; the rest of ADR 185 stands.

The Voice decision is asked again of a Local speaker at every beat its pooled speech changes, all session long, with no fixed window. It is asked against every other Voice not heard at the same moment on its Phone, and against its own Voice without it, if that Voice holds anyone else (another Local speaker, or an Enrolled voice's start-of-session copy). The likeliest answer is taken:

- its own Voice, or "someone new" when it is alone in its Voice: it stays;
- another Voice: it moves there, with its Turns, lines and Bubbles. If its old Voice is left with no Local speakers and no Enrolled voice, that Voice is merged into the new one, as a Merge by Voice name is;
- "someone new" while its Voice holds others: it moves to a new Voice.

A move tells Phones which lines changed Voice. The Phone link's message that said "every line of Voice `was` is now Voice `voice`" now names the lines, by id, so it can move one Local speaker's lines out of a Voice that keeps others. A Merge names every line of the merged Voice. A Saved line goes with the Local speaker that moved if most of its words are that Local speaker's rather than another of the old Voice's: the one on the word's Phone whose Turns cover the word most, or lie nearest it. A Bubble goes if at least half its lines do. An open line that is mostly its own is saved first, then moved.

The Trace says each move and each Merge, with its instant and the decision's chance; the turns moved are said again as given to their new Voice, so the Viewer's Who said it row shows them.

The fit asks each Local speaker at each beat its speech grew, as the app does, against one Voice per Speaker made of the Local speakers decided by then: those decided before it at its first beat, and later every one first decided at an earlier beat. Each Local speaker still weighs 1, shared over those beats. scripts/fit-scorers was rerun.

The Diarization benchmark reports Voice changes: how many times the first Phone's reader saw lines already shown move to another Voice while the Clip played, leaving out the Merges the Benchmark's own Voice names at the end make.

## Considered options

- **Move only into existing Voices, never split to someone new.** Rejected: a Voice is the app's best guess so far (spec #1027), and a Local speaker wrongly joined to an Enrolled voice could then never leave it.
- **Ask again only while a Local speaker holds little speech.** Rejected: the spec asks for no fixed window, and the level would be a hand-set cutoff.
- **Split a Bubble whose lines go two ways.** Not built: such a Bubble mixes two people already, and splitting one changes its translation. It goes with most of its lines.

## Consequences

- On the Diarization benchmark, with #1030 and #1032 merged, every Clip shows as many Voices as it has Speakers in every Condition. 2-speakers-8 heard by 2 Phones shows 2 Voices, not 3. Coverage medians: 78.2% and 78.1% (1 Speaker, 1 and 2 Phones), 67.0% and 66.7% (2 Speakers, 1 and 2 Phones; 63.9% by 2 Phones before). Voice changes: 0 in every Clip, as each correction on the Test set came before its Voice was shown or moved into a Voice not yet shown.
- 2 Phones still trail 1 Phone by 0.1 to 0.3 points of Coverage, with the same Voices shown in both, so the Voice count is not the gap.
- A Local speaker the Diarizer gives a second person moves whole once its pooled speech sounds more like another Voice, taking the first person's lines with it; the drift flag (#1032) is how the owner sees it.
