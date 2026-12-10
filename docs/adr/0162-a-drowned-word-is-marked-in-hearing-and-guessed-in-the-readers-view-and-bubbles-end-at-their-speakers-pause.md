# 162. A Drowned word is marked once in hearing and guessed only in the reader's view, and every reader sees Bubbles, ended by their speaker's pause

**Status:** Fixed by the owner (ADR 103): every reader sees Bubbles; a Bubble ends only at its own speaker's pause or its longest length; a **Drowned word** is shown as a grey "…"; a **Guessed word** is shown only where the conversation clearly points to one answer, always looking guessed, and is never written into the Saved line. Today's approach: how a Drowned word is detected, the Bubble pause and the longest Bubble length, and which model guesses.

**Amends:** ADR 121 § Bubbles ([#456](https://github.com/enochjo/voicewell/issues/456)): a Bubble no longer ends where the translator says what was said naturally ends, and someone else's words in between never end it, whatever their length; readers in the spoken language see Bubbles too, no longer Saved and Live lines. ADR 159's "A Phone reading another language shows only its Bubbles": every Phone does.

**Built so far:** a Bubble's end by its speaker's pause or its longest length ([#679](https://github.com/enochjo/voicewell/issues/679)), and Bubbles as heard for readers in the spoken language, which the Phone page and Watching show alone, with no lines view, and from which the Bench reads those readers' First shown, Final and Erasure ([#680](https://github.com/enochjo/voicewell/issues/680)). Drowned words and Guessed words are decided but not yet built.

When two people talk at once, one Phone's speech model writes at most one voice, so the other person's words come out wrong or not at all: in Talking over each other, only 18 in 100 overlapped words come out right, and 52 are misheard on every Phone (`docs/research/where-lost-words-go-recounted.md`). Separating voices, combining Phones' sound and a speech model taught to follow one voice were tried or ruled out (ADR 121; [#549](https://github.com/enochjo/voicewell/issues/549); [#527](https://github.com/enochjo/voicewell/issues/527)). So the app is honest about what it couldn't hear, and keeps each person's speech whole, instead of showing confident wrong words and sentences broken by whoever cut in.

Each part handles overlap once, where the evidence is:

1. **Hearing marks it.** A word becomes a **Drowned word** where two people are heard talking at once and the word is unsure: the word scorer's chance of it being right is below a cut-off tuned on the Bench, so that marking never makes tcpWER worse. The word scorer, which gives each word heard its chance of being right, is not built yet. Each overlapping speaker can have one. Downstream it is a word like any other.
2. **The Saved line keeps it.** Saved lines are unchanged: their words never move, and Temporary voices learn from them as cut, so a Drowned word stays in the record as heard.
3. **The reader's view makes it readable.** Every reader, in every language, sees Bubbles built one way. A Bubble ends only when its own speaker pauses for the Bubble pause, or when it reaches its longest length; anyone else's words, however many, are a Bubble of their own. A Drowned word shows as a grey "…". A **Guessed word** may replace it, shown over it and looking guessed, only where the conversation clearly points to one answer; a name never said before stays drowned. For a reader in another language, the guess comes from the translation call each Bubble already makes; for a reader in the spoken language, a call is made only for a Bubble holding a Drowned word, so most of their Bubbles cost nothing.

A Bubble ends once the session has heard the Bubble pause past its speaker's last word with no new word from them, or once its speaker's next Live line would begin more than the longest Bubble length after the Bubble's first word. Both are measured in speech time, from the words' own times, never in waiting time on the clock, so a played table replays them the same every time. A Live line is never cut to fit a Bubble (ADR 121). Ending at a pause shows the Bubble's whole translation of everything saved, its last words no longer held back, as ending did before. Both are Bubble dials, starting untuned at a pause of 1.5 s, about twice the 0.7 s pause a Saved line is cut at, so breaths and the gaps between sentences of one turn usually stay under it and a pause to think usually goes over it; and a longest length of 20 s, the longest Saved line length. Only a played table may be given other values. A shorter pause splits someone who stops to think into two Bubbles; a longer one groups more into one, and for a reader in another language the held-back last words of an unfinished sentence then wait longer to show.

The Bench counts a "…" giving way to its Guessed word as no Erasure, and a Guessed word taken back as Erasure. It reports, unlimited, the share of Guessed words that were what was really said.

## Considered options

- **Quietly writing the guess in as heard.** Rejected: a wrong guess would read as speech, against ADR 100's "right words from the right person".
- **Writing the guess into the Saved line.** Rejected: Saved lines' words never move, and voices learn from them.
- **Keeping the translator's "natural end" as a second way a Bubble ends.** Rejected: it exists only for readers in another language, so Bubbles would end by two rules. Cost: someone who pauses mid-thought gets two Bubbles.
- **Keeping the four-word rule for someone else's words.** Rejected: an ordinary interruption ("sorry, is this seat taken?") split the first speaker's sentence.
- **Marking a word drowned where two people are heard and the speech model was unsure of it.** Replaced by the word scorer's chance of the word being right, one figure the cut-off is tuned on.
- **A separate cleanup or guessing call for every Bubble.** Rejected: a call per Bubble for spoken-language readers, for the few that have a gap.
- **Sonnet as the guesser.** Not now: slower and several times the cost; tried only if the guessing Measure shows Haiku makes things up.
- **Giving the guesser what other Phones heard as clues.** Later, only if the guessing Measure calls for it.

## Consequences

- The Phone page's separate lines view for spoken-language readers goes away; the Bench's First shown, Final and Erasure for those readers then come from Bubbles.
- Erasure, First shown and Final read shown text raw (`src/voicewell/bench/scoring/scoring.py`), so the "…" must be scored as the decision above says, not as a shown word taken back.
- Detecting a Drowned word depends on the word scorer and on who a word is credited to, which research on crediting by the Diarizer's chances, Phones voting on words and session word memory may change; Drowned words are built after those are decided.
- Bubbles aren't always in spoken order on screen: an open Bubble keeps growing above someone else's words said after it began, however many.
