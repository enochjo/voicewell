# 185. Each Local speaker joins one Voice by one learned decision

**Status:** Built for #1029 (spec #1027). It supersedes ADR 184 where the two differ, named below; the rest of ADR 184 stands.

Each Phone's Local speakers are who said it. A Local speaker's speech is pooled over every Turn of it, each Turn's voiceprint weighed by its length, whether or not a word was shown in it, and kept after the Phone forgets its Turns. A Turn shorter than the shortest voiceprint (0.25 s) is weighed as that long, the speech its voiceprint was taken over.

One learned decision, the Voice decision, says for a Local speaker how likely it is each Voice known so far, the Group's Enrolled voices among them, and how likely it is someone new. Each Voice gets a weight from exactly two inputs: how alike the two pooled voiceprints point, and the logarithm of the seconds of speech the smaller of the two holds. "Someone new" gets a weight of its own, a Coefficient. Each answer's chance is its weight's share (a conditional logit, or softmax). The likeliest answer is taken. A Voice heard on the Local speaker's Phone at the same moment as it is never an answer; a Voice on another Phone is. Enrolled voices are answers like any Voice, with their start-of-session copy weighed as 10 s of speech, and no allowance for being in the Group.

Each Local speaker is decided once, at the first beat its speech is pooled, and every Turn of it is its Voice's from then on. Revisiting the decision is #1031. The Trace says which Voice each Local speaker joined, when, and how likely the decision found it; the Viewer shows it in the Trace's Who said it lane.

The Voice decision is fitted by scripts/fit-scorers on the Test set's References, and judged on the Diarization benchmark by leave-one-Clip-out Cross-validation (ADR 181). Its training examples come from the app's own replay: each Local speaker as each beat left it. Each is asked against the Voices that the Local speakers decided before it make, one per Speaker by the Reference, in the order the app decides them. Each Local speaker weighs 1 in the fit, shared over its beats. The fit takes the most likely Coefficients, with a pull toward zero too weak to move a fit that has an answer, so Clips that tell people apart perfectly still give finite ones.

The Config loses the who-said-it section: the Clustering threshold, the speaker scorer's inputs, its two fit options and the Merge switch. Nothing is added.

## Where this differs from ADR 184

- **Words from every Phone hearing a Voice are still combined by the word scorer**, unchanged. ADR 184 took each moment's words from the Phone that hears them most clearly. The spec chose to keep combining (#1027).
- **The decision weighs two inputs, and "someone new" is a learned Coefficient.** ADR 184 left one learned number, how much speech a Local speaker needs before it is compared. With a single decision made once, a learned least amount of speech was tried in a replay of the Test set: fitted on lost speech, it settled near 0.8 s and fixed nothing the decision got wrong.

## Considered options

- **Wait for a surer answer before deciding**, such as a chance of 90%. Rejected: the level would be a hand-set cutoff, which the spec forbids. In the replay, wrong answers came from the first 0.4 to 0.8 s of a Local speaker's speech and were sure of themselves, so a sureness level fixed them only partly.
- **Fit on every Local speaker against all the others heard at that beat**, rather than those decided before it. Rejected: a newcomer heard by two Phones then always "joins" its own other Local speaker, so the fit learned that little speech means someone already heard, and a stranger's first 0.1 s joined an Enrolled voice.
- **Weigh likeness by speech** (likeness times the logarithm of seconds) in place of speech alone. Close in the replay; left out as the spec names speech as its own input.

## Consequences

- On the Diarization benchmark against the last kept run, medians: 1 Speaker shows 1 Voice (was 8, or 6 with 2 Phones); 2 Speakers show 2 (was 13, or 11). Coverage rises from 69.6% to 78.2% (1 Speaker, 1 Phone), 69.4% to 78.1% (1 Speaker, 2 Phones), 54.8% to 68.5% (2 Speakers, 1 Phone) and 54.3% to 63.9% (2 Speakers, 2 Phones). Purity holds at 99.1% and 99.2%.
- **A decision made from little speech can be wrong for good.** On 2-speakers-8, the second Phone's Local speaker for one Speaker was decided from 0.4 s of speech, whose voiceprint sounded unlike that Speaker's pooled voice (0.18) though the whole of it later sounded alike (0.94). It made a third Voice, which is most of why 2 Speakers heard by 2 Phones rise less than by 1. On 1-speaker-5, late new Local speakers of one person made a second Voice. Revisiting the decision (#1031) is the remedy both point to.
- The fake Listener in the Benchmark's tests hears one Phone, so its Clips hold no Local speaker that is someone already heard; the fit then gives Coefficients that make everyone new, rather than stopping.
