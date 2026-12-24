# The Benchmark before the rebuild

**What counts as no worse.** For each Condition, the medians and pooled figures decide:

- Coverage, Purity, Word error rate, Deletions and Insertions may be up to 1 percentage point worse.
- Median Latency may be up to 0.15 seconds worse, and the median Quality estimate up to 0.15. They moved by up to 0.13 between the last two kept runs.
- The median number of Voices, Voice changes and Normalized erasure may not be worse.

Minimums, worsts and single Clips are shown but don't decide, as they jump about from run to run.

These come from the last kept run of each part, read from its results on 24 December 2026. Nothing was run to get them. The percentages are to two places; the results hold four.

**Kept in** the owner's Benchmark folder, `/Users/enochjo/github/voicewell/benchmark-data/runs/`, which is outside git:
- Diarization: `2026-12-23-0716-diarization`, played on commit `4a9ba82`, shipped Config, took 50 s.
- Translation, English → Korean: `2026-12-18-0742-translation-eng_Latn-kor_Hang`, played on commit `0e5e60c`, shipped Config, took 74 s.

**Made by** `scripts/bench diarization` and `scripts/bench translation "eng_Latn→kor_Hang"`. The first is free. The second asks Haiku only what no run has asked before.

## Diarization

| Condition | Coverage median / minimum | Purity median / minimum | Voices median / farthest | Word error rate, pooled | Deletions median | Insertions median | Voice changes median |
|---|---|---|---|---|---|---|---|
| 1 speaker heard by 1 phone | 79.72% / 75.46% | not scored | 1 / 1 | 25.28% | 13.98% | 2.06% | 0 |
| 1 speaker heard by 2 phones | 80.94% / 76.10% | not scored | 1 / 1 | 23.72% | 8.18% | 2.67% | 0 |
| 2 speakers heard by 1 phone | 70.19% / 62.21% | 99.55% / 99.36% | 2 / 2 | 34.57% | 21.00% | 2.07% | 0 |
| 2 speakers heard by 2 phones | 70.24% / 63.25% | 99.33% / 99.11% | 2 / 2 | 33.04% | 16.29% | 3.10% | 0 |

Higher is better for Coverage and Purity. Voices are better nearer the number of Speakers. Lower is better for the rest.

## Translation, English → Korean

| Condition | Latency median / worst | Normalized erasure median / worst | Quality estimate median / worst |
|---|---|---|---|
| 1 speaker heard by 1 phone | 4.969 s / 10.472 s | 0 / 0 | 1.6953 / 13.5000 |
| 1 speaker heard by 2 phones | 4.899 s / 10.472 s | 0 / 0 | 1.4609 / 15.1875 |
| 2 speakers heard by 1 phone | 4.502 s / 9.346 s | 0 / 0 | 1.5742 / 15.0000 |
| 2 speakers heard by 2 phones | 4.492 s / 10.854 s | 0 / 0 | 1.6016 / 15.0000 |

Lower is better for all. Latency leaves out each translation's own wait, played as a fixed 2 seconds, so a reader waits about 2 seconds longer than the figure.

## How soon words first show

The same Diarization run also kept, for each finished line, the median wait from a word being said to it first showing. Over a Condition's lines the median is 1.60 s (1 speaker, 1 phone), 1.63 s (1 speaker, 2 phones), 1.70 s (2 speakers, 1 phone) and 1.68 s (2 speakers, 2 phones), leaving out the GPU's own time. It is no Metric, but a design that made it longer would be noticed. Worked out here from what the run kept.

## Clip by Clip, Diarization

| Condition | Clip | Coverage | Purity | Voices | Word error rate | Deletions | Insertions |
|---|---|---|---|---|---|---|---|
| 1 speaker heard by 1 phone | 1-speaker-1 | 75.46% | – | 1 | 36.76% | 18.24% | 2.06% |
| 1 speaker heard by 1 phone | 1-speaker-2 | 85.99% | – | 1 | 25.07% | 13.98% | 1.85% |
| 1 speaker heard by 1 phone | 1-speaker-3 | 78.21% | – | 1 | 12.72% | 3.53% | 4.24% |
| 1 speaker heard by 1 phone | 1-speaker-4 | 88.90% | – | 1 | 10.75% | 2.87% | 3.58% |
| 1 speaker heard by 1 phone | 1-speaker-5 | 79.72% | – | 1 | 39.69% | 19.85% | 0.76% |
| 1 speaker heard by 2 phones | 1-speaker-1 | 76.10% | – | 1 | 34.41% | 14.41% | 2.06% |
| 1 speaker heard by 2 phones | 1-speaker-2 | 86.87% | – | 1 | 20.84% | 8.18% | 2.37% |
| 1 speaker heard by 2 phones | 1-speaker-3 | 78.50% | – | 1 | 14.13% | 3.18% | 6.36% |
| 1 speaker heard by 2 phones | 1-speaker-4 | 89.82% | – | 1 | 10.04% | 1.08% | 3.94% |
| 1 speaker heard by 2 phones | 1-speaker-5 | 80.94% | – | 1 | 38.93% | 17.56% | 2.67% |
| 2 speakers heard by 1 phone | 2-speakers-6 | 64.92% | 99.56% | 2 | 30.60% | 21.00% | 2.49% |
| 2 speakers heard by 1 phone | 2-speakers-7 | 76.53% | 99.41% | 2 | 28.93% | 19.63% | 2.07% |
| 2 speakers heard by 1 phone | 2-speakers-8 | 70.19% | 99.55% | 2 | 42.11% | 26.58% | 2.63% |
| 2 speakers heard by 1 phone | 2-speakers-9 | 62.21% | 99.36% | 2 | 48.80% | 28.40% | 2.00% |
| 2 speakers heard by 1 phone | 2-speakers-10 | 72.20% | 99.70% | 2 | 28.73% | 20.36% | 0.45% |
| 2 speakers heard by 2 phones | 2-speakers-6 | 67.66% | 99.48% | 2 | 28.11% | 14.23% | 4.63% |
| 2 speakers heard by 2 phones | 2-speakers-7 | 77.82% | 99.23% | 2 | 27.07% | 15.50% | 3.10% |
| 2 speakers heard by 2 phones | 2-speakers-8 | 70.24% | 99.44% | 2 | 40.00% | 21.58% | 3.42% |
| 2 speakers heard by 2 phones | 2-speakers-9 | 63.25% | 99.11% | 2 | 49.60% | 27.60% | 2.40% |
| 2 speakers heard by 2 phones | 2-speakers-10 | 73.37% | 99.33% | 2 | 27.38% | 16.29% | 2.71% |

## Clip by Clip, Translation

| Condition | Clip | Latency median / worst | Quality estimate median / worst |
|---|---|---|---|
| 1 speaker heard by 1 phone | 1-speaker-1 | 4.844 s / 8.010 s | 1.8359 / 9.8750 |
| 1 speaker heard by 1 phone | 1-speaker-2 | 4.291 s / 9.809 s | 1.9688 / 9.1250 |
| 1 speaker heard by 1 phone | 1-speaker-3 | 5.426 s / 9.206 s | 2.3672 / 10.0000 |
| 1 speaker heard by 1 phone | 1-speaker-4 | 5.306 s / 10.271 s | 1.3984 / 13.3125 |
| 1 speaker heard by 1 phone | 1-speaker-5 | 4.492 s / 10.472 s | 1.2500 / 13.5000 |
| 1 speaker heard by 2 phones | 1-speaker-1 | 4.904 s / 7.447 s | 2.3125 / 15.1875 |
| 1 speaker heard by 2 phones | 1-speaker-2 | 4.291 s / 6.814 s | 1.4453 / 8.3125 |
| 1 speaker heard by 2 phones | 1-speaker-3 | 5.301 s / 10.311 s | 1.6094 / 8.9375 |
| 1 speaker heard by 2 phones | 1-speaker-4 | 5.125 s / 8.763 s | 1.3359 / 12.0625 |
| 1 speaker heard by 2 phones | 1-speaker-5 | 4.643 s / 10.472 s | 0.8594 / 12.1875 |
| 2 speakers heard by 1 phone | 2-speakers-6 | 4.663 s / 7.427 s | 1.2656 / 5.2500 |
| 2 speakers heard by 1 phone | 2-speakers-7 | 4.301 s / 8.713 s | 1.4453 / 15.0000 |
| 2 speakers heard by 1 phone | 2-speakers-8 | 4.824 s / 9.346 s | 1.4453 / 12.1875 |
| 2 speakers heard by 1 phone | 2-speakers-9 | 4.502 s / 8.090 s | 1.5625 / 11.3750 |
| 2 speakers heard by 1 phone | 2-speakers-10 | 4.427 s / 7.788 s | 2.1406 / 11.1250 |
| 2 speakers heard by 2 phones | 2-speakers-6 | 4.603 s / 9.668 s | 1.4688 / 7.1875 |
| 2 speakers heard by 2 phones | 2-speakers-7 | 4.381 s / 7.889 s | 1.5000 / 15.0000 |
| 2 speakers heard by 2 phones | 2-speakers-8 | 5.105 s / 7.487 s | 1.3750 / 12.1875 |
| 2 speakers heard by 2 phones | 2-speakers-9 | 4.386 s / 10.854 s | 2.1094 / 9.7500 |
| 2 speakers heard by 2 phones | 2-speakers-10 | 4.412 s / 8.663 s | 2.1562 / 10.5000 |

**What these runs don't show.**
- The translation run is older than two changes: the word list was dropped (23 December), and Voicewell was rebuilt (24 December). The Diarization run is older than the second. That rebuild's own report says the words of the 10 Clips came out the same, with the last Bubbles grouped differently in 4 Clips.
- The Clips are 2 minutes long, in English, with 1 or 2 Speakers and 1 or 2 Phones. Nothing measures Korean or Khmer speech, longer sessions, more people, or a real GPU's delay.
