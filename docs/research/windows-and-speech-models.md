# Which window, Times heard and speech model: one rental's Recorded hearings scored on the Mac

**Conclusion: a 4 s window heard twice stays the default. It shows words soonest and asks the least of the GPU, and its word scores match the longer windows' within about 1%. The 3B scores almost the same as the 1B on the Bench, and half precision costs the 3B no words. At this setting one RTX A5000 keeps up with 5 Phones, not 10.**

## How it was measured, 2026-11-21

One Bench rental of an **A40, 48 GB, secure, $0.59/h**, ran **100.1 minutes**, about **$0.98**. The GPU was ended and confirmed gone. It made 900 Recorded hearings of Test clip set `18e74d09`: all 100 Test clips with each of three builds (the 1B at half precision, the 3B at half and the 3B at full precision) at each of three windows:

- **4 s heard twice:** a beat every 2 s.
- **6 s heard three times:** a beat every 2 s, with more sound around each word.
- **6 s heard twice:** a beat every 3 s, so fewer Grid runs.

The 3B at full precision was recorded at all three windows, not only at the working one. One rental hears every build at every window asked, and the extra hearings cost only minutes. 8 s windows weren't recorded: a beat of 4 s or more can't show words within about 2 s.

All 900 were then replayed and scored on the Mac, every Scenario at once. Main's scores couldn't be shown beside them, because main's app predates the Clock match area and the Bench can't enter it. Each hearing took 9 to 12 minutes on the GPU, which was nearly idle: playing the session around the models, not the models themselves, set the pace.

## Scores

Character errors are averaged over the five Scenarios. Time to final is how long after a word is said its Saved line arrives, on the audio's own clock, so it leaves out the GPU's time. Doubling is the share of words kept from more than one Phone, the worst Scenario shown.

| Build | Window | Character errors shown | Errors on the speaker's words (background sound) | Time to final | Doubling | Voices told apart | Hand-overs found |
|---|---|---|---|---|---|---|---|
| 1B half | 4 s × 2 | 0.415 | 0.539 | 4.20 s | 0.000 | 0.279 | 0.85 |
| 1B half | 6 s × 3 | 0.399 | 0.500 | 4.90 s | 0.000 | 0.302 | 0.80 |
| 1B half | 6 s × 2 | 0.406 | 0.491 | 5.27 s | 0.000 | 0.321 | 0.75 |
| 3B half | 4 s × 2 | 0.410 | 0.549 | 4.12 s | 0.000 | 0.278 | 0.85 |
| 3B half | 6 s × 3 | 0.404 | 0.550 | 4.86 s | 0.003 | 0.313 | 0.80 |
| 3B half | 6 s × 2 | 0.411 | 0.514 | 5.17 s | 0.000 | 0.349 | 0.75 |
| 3B full | 4 s × 2 | 0.410 | 0.546 | 4.10 s | 0.000 | 0.277 | 0.85 |
| 3B full | 6 s × 3 | 0.402 | 0.543 | 4.87 s | 0.003 | 0.309 | 0.80 |
| 3B full | 6 s × 2 | 0.410 | 0.512 | 5.17 s | 0.000 | 0.352 | 0.75 |

What the scores say:

- **Window.** Longer windows lower the character errors by at most 0.016, about 4% of them, and only on some Scenarios. They make every word final about 0.7 to 1.1 s later and find fewer Hand-overs. Longer windows do tell voices apart better.
- **Model.** The 3B and the 1B score within 0.005 of each other at 4 s × 2. These Test clips are English meetings with heavy overlap and noise, so they may not show what the 3B gains on the Groups' other languages. **[inferred]**
- **Precision.** The 3B at half and at full precision differ by at most 0.002 on every measure. Half precision costs no words here.
- **Doubling** is nearly zero everywhere: picking's handover fix holds at every window.

## The memory each build used

This is the most memory in use on the whole GPU while the build heard all three windows. The Test clips have at most two Phones, so the trips were small.

| Build | Most GPU memory in use |
|---|---|
| 1B half | 3.4 GB (3,384 MiB) |
| 3B half | 7.4 GB (7,358 MiB) |
| 3B full | 13.2 GB (13,224 MiB) |

The 24 GB the Card picker asks for the 3B at full precision was reasoned, not measured. With two Phones' trips it used 13.2 GB, so a 16 GB Card would probably hold it at small trips. **[inferred]** The full trip of the most Phone beats a trip may carry wasn't played, so the 24 GB stays.

## The choice: 4 s heard twice

How much the GPU does grows with how many seconds of window it hears for each second of audio. That is 8 s at 4 s × 2, 12 s at 6 s × 2 and 18 s at 6 s × 3. 4 s × 2 asks the least, shows words soonest and loses about 1% on word scores. So it stays the default: Times heard 2, a beat every 2 s. The longer windows would cost the GPU more for each Phone, with 10 Phones already out of reach.

## The Phone ladder at 4 s × 2 with the 3B at half precision

Played on an **RTX A5000, 24 GB, secure, $0.27/h**, 3 minutes a count; the climb is in `phone-ladder.md`. **It keeps up with 5 Phones and falls ever further behind at 6, so 10 Phones weren't reached.** Speech to words rose about 0.5 s with each Phone from 3 Phones on, so the work of a trip grows with the Phones it carries: Shared trips at half precision didn't make it flat. **[inferred]** One 4 s window's hearing took about 0.4 s even with one Phone, far more than a 3B model's work on 4 s of audio should take on this Card. Finding where that time goes needs a profile on a GPU. It is the next step before any window could reach 10 Phones. Tuning the window by guesswork is not.

## The live check at 2 Phones

The ladder's 2-Phone session doubles as the live check owed from #798. Every message its readers were sent was kept with when it was sent. Each Saved line's words were then followed back through its Live line. A word's time is its line's first and last word times spread evenly across its words. That spread is exact for the last word and approximate for the rest.

| | Median | 90th percentile |
|---|---|---|
| A word first shows on the Live line | 1.7 s | 3.3 s |
| The word shown is the right word | 2.0 s | |
| The word becomes final | 2.4 s | 3.7 s |
| Its Saved line arrives | 4.8 s | |
| The last word of a line first shows | 1.4 s | |

- **How soon words show.** Words show within about 2 s at the median, as planned. One in ten takes over 3 s: a word just after a beat waits nearly a whole beat, plus the trip.
- **Words stay put when the Saved line arrives.** 35 of the 39 Saved lines that had a Live line hold exactly the words their Live line showed as final.
  - Often the Live line had run on past the Saved line's cut. Those extra words then started the next line, unchanged.
  - In 3 lines, the first final words left the Live line and became the end of the line before.
  - In 1 line, a final word changed spelling, "aokey" on the Live line to "okay" in the Saved line.
- **Keeping up.** With a trip every 2 s, the GPU kept up at 2 Phones, with no waiting.

At 1 to 4 Phones these figures barely move. At 5 Phones words first show at 2.5 s and are final at 3.2 s. At 6 Phones the GPU falls behind.
