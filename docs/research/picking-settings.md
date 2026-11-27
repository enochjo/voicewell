# Picking's settings: where each value came from

> **History, not requirements.** This note records what the earlier build did and measured. Nothing here has to be built again. Build the simplest thing the ADRs describe, and add one of these rules only when the Bench or a real session shows what goes wrong without it (`CODING_STANDARDS.md`, Handle only the cases that happen). The note keeps some of the earlier build's words; the glossary's words are the ones to use.

**Conclusion: only the margin and the chance of speech were swept against alternatives (#435). The same-speech correlation and the wait before same speech is judged were each checked against one other value. The waits and look-backs come from measurements of the real session and short cut-in tests, and were built at those values without being swept. The rest are starting points from #430's research pass, kept because nothing went wrong with them, and were never tuned.**

Recovered for #961 (November 2026) from the lab's deleted defaults document (git, `e6df1b2^`, its picking section), the research notes it named (git, `3db2199^`: the picking verdicts, measures, leak and switching, second person, muting, timing and fair levels notes), and the comments on #430, #435, #437, #438 and #439. Those issues were filed in the project's earlier repository, which became this one, so the issue numbers are unchanged.

## How it was measured, 2026-11-15 and 2026-11-16

All of it was done in the earlier Mac app, which had the same picking and the same 32 ms frames of speech chance as today's.

- **Real Phones:** the levels of the real three-Phone session `78b3055c`, with no transcription. That session has 61 pairs of Lines that overlap in time and that the old text merge missed, and 157 that it had joined as the same speech.
- **Staged sessions:** the old lab's scenes from a room builder, with captioned YouTube clips placed at seats around Phones. The scenes are `ordinary`, `heavy-overlap`, `tight-turns`, `korean`, `two-languages`, `one-far-phone` and the three `far-main-voice` scenes, where the talker is far from every Phone. They were scored by a quick level-only check against the captions. It measured how often the right Phone was picked, how often both people were kept while two talked at once, and how much leak was counted. Some runs also scored error rates on short stretches of the scenes, with transcription.
- **The big finding of the research pass (#430):** real Phones differ far less than the room builder made them. On `78b3055c` the loudest Phone was a median 3 dB above the next, against about 12 dB in the scenes. Rules that decide frame by frame passed in the scenes and failed on real Phones. Rules held over 0.3 to 0.5 s survived.

None of these tools exists in today's repository. Re-measuring any setting is its own issue, on the Bench.

## The margin and the chance of speech (#435)

The margin is one rule with one number. It says how far a Phone's level may stray from what a current speaker's level pattern predicts and still be that speaker, overheard. Past it, the speech proposes a second person. The research pass started the leak margin (leak being its word for what is now called overheard) at 6 dB and the second-person rise at 8 dB, on different smoothing, and left joining them as an open question. #435 joined them on the app's 32 ms frames, with levels smoothed over 0.25 s and held for 60% of the last 0.3 s. It swept the margin over 6, 7, 8 and 10 dB, with the chance of speech at 0.35:

| Margin | 61 missed pairs: two Phones picked | 157 joined pairs: two picked | Second-person picks a minute | `heavy-overlap`: both kept | `two-languages`: both kept | `far-main-voice-mixed`: overheard |
|---|---|---|---|---|---|---|
| **6 dB** | 6.9% | 20.3% | 7.4 | **73%** | **94%** | 19.0 s |
| 7 dB | 8.1% | 19.9% | 6.1 | 57% | 87% | 19.1 s |
| 8 dB | 4.6% | 15.0% | 4.8 | 63% | 46% | 19.2 s |
| 10 dB | 2.3% | 11.5% | 3.0 | 33% | 26% | 45.4 s |

6 dB keeps both people while two talk at once best. Its false second-person time on the missed pairs is near 7 and 8 dB's. 10 dB let overheard words in. The research pass had found the same trade: at 8 dB, two people seated 0.5 m apart were missed more often, and at 6 dB a head turn fired more often. The head turn is guarded separately, by the speaker's usual level.

The chance of speech was moved off the speech detector's usual 0.5, so that a far voice still counts as speech. At 0.35, `far-main-voice` was right 90% of the time against 82% at 0.5, and `far-main-voice-korean` 54% against 39%. False second-person time was no higher than at 0.5. No other value was tried.

## Telling the same speech heard on two Phones

**The same-speech correlation, 0.6 (#439).** The research pass used 0.6 as its bar for "one source" between two Phones' levels. At that bar, 163 of the 182 pairs of Lines on `78b3055c` that overlap in time passed as the same speech. It has a blind spot: a far voice under a near one still correlated at 0.92. #439 added the test once the text merge was deleted and copies of one talker on two Phones began to show. Its first run without the test showed 22 such pairs on four scenes, and 23 with it. The two conditions beside the bar came from runs too. The gap between the two Phones must stay within half the margin, so that a hand-over isn't dropped. A Phone that hears the talker clearly louder isn't dropped, so that a talker moving to their own Phone isn't dropped. #430's review then kept the second condition only for a new turn. **0.6 itself was never swept.** Since #452 the Diarizer and Voices decide first where they can tell, and this test decides where they can't.

**The wait before same speech is judged, 2.0 s (#430's review).** It was added at 1.0 s. Over about 31 frames the correlation found same speech where there was none: `heavy-overlap` was right 96% with both people kept 78% of the time, and `tight-turns` 95% and 61%. At 2.0 s the figures were 99% and 84%, and 100% and 84%. Only those two values were tried. #452 tried letting the Diarizer and Voices decide instead of this wait, on six scenes' stretches. The error rate rose to 24.4–30.4% with 34–46 pairs shown twice, against 19.0% and 22 pairs with the wait kept.

**How long before a second person's rise their own Diarizer speaker must have been heard talking, for them to be the same speech as someone picked, 0.2 s.** This value was taken from the Diarizer's shortest turn when #452 first needed it, and became a setting of its own in #442's review with nothing changed. **Never tuned.**

## Waits and look-backs

**The wait for the slowest Phone, 1.0 s (#430, built in #436).** On `78b3055c` the slowest Phone was behind the fastest by a median 0.09 s, 0.64 s at the 95th percentile, 0.91 s at the 99th and 3.2 s at most. It was over 1 s in 0.84% of seconds, in bursts. Without a cap, every decision waits on the worst Phone. Built at this value and never swept.

**The look-backs for a newly picked Phone: 0.3 s before where its evidence began, at most 3 s, and 1.4 s when the start isn't known (#430, built in #438).** In 9 staged cut-ins, starting from the true start kept the first word 7 times, and starting 0.2 s late kept it none. Reaching 1.5 to 2.5 s back took in 5 to 9 of the other speaker's words. The held second-person rule picks 0.2 to 0.35 s late, so the look-back starts from where the rise began. 1.4 s is the fallback the same test suggested. #438 built them and won back first words: cut-ins kept their first word in 19 of 33 turns, against 17 before picking and 12 without the look-back. **None of the three was swept.**

**The wait for a second person's first words, 5.0 s (#430's review).** A starting point: a Line closes 0.7 s into a pause and its job takes about a second, more when jobs queue. **Never tuned.**

## Starting points from #430's research pass, never tuned

#435 kept these at the values #430 gave, and nothing has measured them since:

- **Smoothing, 0.25 s.** The research pass found that frame-by-frame rules flickered on `78b3055c`. It named 0.2 to 0.25 s.
- **Hold, 0.3 s at a 60% share.** Frame by frame, the second-person rule fired on 68% of one person's speech on `78b3055c`. Held this way it fired on about 7%. 60% of 0.5 s gave 8.7%. Only those two holds were compared.
- **Level pattern learned over 60 s.** The research pass named the last 30 to 60 s of that speaker.
- **Usual level over the last 10 s.**
- **Counted speech widened 0.1 s before and 0.2 s after,** from other people's practice (Dines' collar, Shure's hold). It was not measured here.
- **Background noise level at the 10th percentile of frames without speech, over 120 s.** On `78b3055c` the Background noise level picked the owner's Phone right 85% of the time, against 78% for the background between words, which carries the talker's own word tails. It stayed right under every gain difference tested. Only the 10th percentile was tried.
- **The gap before a Phone's own speech returns, 0.1 s (built in #437).** A muted stretch that reached 100 ms into the next word kept that word only 50 to 66% of the time, against 82% unmuted.
- **A Phone counts as processed when its Background noise level sits 6 dB under the others', or when 20% of its frames without speech are digital silence.** These are starting points. No lab Phone processes its audio, so neither was ever tested against one.

## Numbers inside picking that aren't settings

These are starting points from #435 and #430's review, all untuned: the frames a level pattern, a Background noise level and a usual level need before they are used; how often they are worked out again; the dips bridged when finding where a rise began; the pause that ends a turn and how far back it is looked for; how soon before a rise a speaker counts as carrying on; how many speakers' level patterns are kept; how much speech the processed check compares over; and the level taken as digital silence. The test that a Phone hearing the talker as before must hear them within a quarter of the margin was tried once against half, with `heavy-overlap` right 96% against 91%.
