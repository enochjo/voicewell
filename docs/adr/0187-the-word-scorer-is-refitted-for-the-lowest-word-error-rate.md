# 187. The word scorer is refitted for the lowest Word error rate, and a spot is final once every Grid run hearing it has arrived

A reader missed words a Phone clearly heard: Deletions were 18–31% of words said (run `2026-12-18-0444-diarization`). Spec #1037 decided three things, each aimed straight at the lowest **Word error rate**, so that a missed word and a wrongly added one cost the same.

**A spot is final once every Grid run hearing it has arrived**, from every Phone still heard. That is a fact, not a timer. Before, a spot became final before a second Grid run arrived, and a later word near it was thrown away unscored. Partial words still show at once. When a Phone's Recording ends, all its Grid runs have arrived, so its last words are scored and saved as soon as no Phone still heard is to hear them.

**One heard word is still dropped before it is shown: one arriving where its voice's words were already made final.** A saved line never changes (letting a late word correct one is out of the spec's scope), and showing it would write that moment twice. It only happens to a Phone placed late, whose earlier Grid runs arrive after the others have made that moment final. A word whose moment no line has saved is never dropped, however late it comes. Each drop is a "word dropped" moment in the Trace, naming the final words it came after. In run `2026-12-18-0741-diarization` it dropped no spot with 1 Phone, and 45 and 34 spots with 2 Phones (2.9% and 2.0% of final spots), 43 of them in one Clip whose second Phone was placed 8 s late. The rule it replaced dropped every word arriving behind the point where words were final, saved moment or not.

**The word scorer is refitted, by scripts/fit-scorers on the Mac, on rows grouped by the References' Speakers**, so who said it can never move the fit. The training examples come from the app's own replay of the Test set's Stored model outputs: the words the app weighed at each beat, lined up into spots beat by beat as the app lines them up, but regrouped by the References' Speakers rather than by Voice, so a spot can differ from the app's where who-said-it erred. Each spot is labelled with the Reference word lined up with it, or with nothing said here if none was said. A spot's candidates share its chance (a conditional logit), and the likeliest is shown. The fit is judged by leave-one-Clip-out Cross-validation (ADR 181).

The spec asked for every final spot to be an example. A spot where the word said is none of its candidates is left out instead: showing a wrong word there costs the Word error rate what showing nothing does, so it teaches nothing. Labelling those spots nothing said here raised the Word error rate in every Condition, by 1.1 to 1.6 points (run `2026-12-18-0654-diarization`).

**Every hand-set number was learned or deleted (#1041).** An input stayed only if removing it raised the Cross-validated Word error rate. Two Coefficients are left: nothing said here's start, and the speech model's sureness in a word. A word's own start went, as only the difference between the two starts matters. Words join a spot where their times overlap. These went: decoding's runner-up texts, the Diarizer's two-at-once chance, the other inputs, every hand-set window, `drowned_nudge`, and the whole `[needs_a_word_scorer_refit]` Config section.

**The Drowned word is deleted (#1042).** The Drowned word, its grey "…", Haiku's bracketed guesses and their translation were kept only if they earned it. Under Cross-validation the refitted scorer picked a Drowned word in no Clip of any Condition (run `2026-12-18-0630-diarization`), as its start fell below silence's in every fold. A spot's candidates are now each spelling heard there and nothing said here.

Word error rate, pooled per Condition (1 speaker 1 Phone, 1 speaker 2 Phones, 2 speakers 1 Phone, 2 speakers 2 Phones):

| Run | | | | |
|---|---|---|---|---|
| Before the spec, `2026-12-18-0444-diarization` | 31.7% | 30.3% | 42.8% | 41.0% |
| After #1042, `2026-12-18-0653-diarization` | 26.2% | 24.9% | 36.0% | 34.6% |
| After, `2026-12-18-0741-diarization` | 24.7% | 23.3% | 34.7% | 33.3% |

Coverage and Purity held. One who-said-it figure got worse: in both 1-speaker Conditions, one Clip shows a single 0.08 s word, "for", under a second Voice, so Voices' farthest is 2 rather than 1. It came with deleting the input counting the Grid runs that heard a spot (#1041). Keeping that input removes the extra Voice but raises the Word error rate in three Conditions (run `2026-12-18-0609-diarization`), so it stays deleted.

Waiting for every Grid run made translated Clauses about 1 s slower to show: median Latency rose from 3.5–3.8 s to 4.5–5.0 s (runs `2026-12-18-0450-translation-eng_Latn-kor_Hang` to `2026-12-18-0742-translation-eng_Latn-kor_Hang`).

## Considered Options

- **Keep the word scorer's numbers as first fitted (ADR 164).** They could not be fitted again, as the tool that made their training examples had been deleted. They chose silence over words every Phone heard, sure of them.
- **Keep the Drowned word and Haiku's guesses (ADR 165).** Dropped: the refitted scorer never picks one.
- **Label a spot whose said word is no candidate as nothing said here.** That raised the Word error rate in every Condition, by 1.1 to 1.6 points (run `2026-12-18-0654-diarization`), so such spots are left out.
- **Show every heard word.** A replay put the Word error rate at 27.9%, 29.6%, 38.0% and 37.9%, above the refitted scorer's, as many shown words were wrong.
