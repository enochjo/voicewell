# What trusting each Phone's Local speakers would change

**Conclusion: taking each Phone's Diarizer slot (its Local speaker) as the person, and nothing else, would show 1 Voice for 1 Speaker where the shipped app shows 8 (median, 1 phone), 2 for 2 where it shows 13, raise Coverage by 9 to 16 points counting only Turns with a shown word (13 to 20 counting every Turn), and keep Purity at 99%. No slot drifted to the other Speaker in any 30 s stretch, though one Speaker was split late into extra Local speakers in 1-speaker-5. What Coverage still lacks is speech the Diarizer never marked, not the wrong person: about four-fifths of the speech in no Voice has no Diarizer turn at all. Separately, 25 to 37% of the words said are never shown, and that is not caused by who said it. The Clips are 2 minutes long with 1 or 2 Speakers, so this shows nothing about long sessions or more people.**

Measured on 18 December 2026 on English's Test set (fingerprint `065ac523…`), read-only, at `0a374687`, for ADR 186, which ADR 207 replaced on 27 December 2026. Neither measurement changed the app or its Config. Corrected the same day against later replays at `b6f001c4`: the share of words never shown, the half-second rule, the Coverage gain and 1-speaker-5's late split.

## 1. What the speech in no Voice is

The shipped Config was replayed through the Diarization benchmark, which kept run `2026-12-18-0020-diarization`, with a read-only hook.

Coverage counts Reference speech time, not words: each Speaker's Reference spans joined together are the whole, and each Diarizer Turn, all Phones pooled, is credited to the Voice whose shown words overlap it most. A Turn no shown word overlaps is in no Voice (the Coverage code, in `src/voicewell/benchmark/parts/diarization.py` until ADR 210 replaced that Benchmark). So "in no Voice" is Reference time under no Turn that has a word.

Shares of Speaker time:

| Condition | In no Voice | Under no Diarizer Turn | In a Turn with no word shown | Shown word outside every Turn |
|---|---|---|---|---|
| 1 speaker, 1 phone | 19.9% | 16.3% | 3.6% | 0.7% |
| 1 speaker, 2 phones | 19.5% | 15.8% | 3.7% | 0.8% |
| 2 speakers, 1 phone | 24.5% | 18.9% | 5.6% | 1.5% |
| 2 speakers, 2 phones | 25.3% | 18.4% | 6.9% | 1.5% |

- Counted by words: 9–14% of Reference words lie mostly in no Voice. Reference words with no shown word near them in time: 23% with 1 Speaker, 26–30% with 2.
- Words never shown, counted as the Benchmark's tcpWER deletions: 25.2% (1 speaker, 1 phone), 24.9% (1 speaker, 2 phones), 36.1% (2 speakers, 1 phone) and 37.2% (2 speakers, 2 phones). A replay that gave every Diarizer stretch to its true Speaker left these unchanged (74.1→74.1, 75.8→75.8, 66.4→65.9 and 66.2→67.1% of words said were shown), so who said it does not cause them. Only 0.3–0.6% of words said had no Turn and nothing heard; about 90% of the missing words lie under a Turn where the speech model heard something, and are dropped later, when the words to show are chosen.
- The rule that never showed a word more than 0.5 s from every Turn on its Phone (`nearest_turn_seconds`) dropped no words: making the distance unlimited changed nothing. #1030 removed it.
- The 2-speaker figures here (about 25%) are below the 27–29% measured for PR 1016, probably because that measurement averages per Clip rather than pooling time; the 1-speaker figures match.

## 2. Each Phone's Local speaker as the person

Each Clip's Stored model outputs were read directly. For one Phone, every Diarizer Turn was joined by its slot number, and each slot taken as one Voice; Coverage and Purity were then computed by the Diarization benchmark's own helpers, so only the choice of Voice differs from a run. Two crediting rules:

- **Time:** every Turn counts, shown word or not.
- **Shown:** a Turn counts only if it overlaps a Saved line that run `2026-12-18-0020-diarization` showed for that Clip. Lines stand in for word times, so this is slightly more generous than the benchmark's own rule.

Against that run, the shipped Config played by Cross-validation:

| 1 phone | Coverage median / lowest | Purity median / lowest | Voices median / total |
|---|---|---|---|
| 1 speaker, Local speaker (time) | 82.7% / 78.1% | – | 1 / 8 |
| 1 speaker, Local speaker (shown) | 78.2% / 71.0% | – | 1 / 8 |
| 1 speaker, shipped | 69.6% / 65.4% | – | 8 / 33 |
| 2 speakers, Local speaker (time) | 74.6% / 70.5% | 99.1% / 98.7% | 2 / 11 |
| 2 speakers, Local speaker (shown) | 70.8% / 58.1% | 99.3% / 99.1% | 2 / 11 |
| 2 speakers, shipped | 54.8% / 34.0% | 98.75% / 96.8% | 13 / 73 |

Clip by Clip, first Phone, time rule (Coverage, Voices; shipped in brackets):

| Clip | Length | Local speakers' speech | Coverage | Voices |
|---|---|---|---|---|
| 1-speaker-1 | 120 s | 74.4 s | 78.1% (65.4%) | 1 (8) |
| 1-speaker-2 | 120 s | 90.6 s | 87.8% (69.6%) | 1 (8) |
| 1-speaker-3 | 114 s | 79.2 s, 0.3 s | 79.2% (71.8%) | 2 (5) |
| 1-speaker-4 | 117 s | 93.0 s | 89.3% (87.8%) | 1 (3) |
| 1-speaker-5 | 120 s | 80.4 s, 5.5 s, 1.2 s | 82.7% (68.3%) | 3 (9) |
| 2-speakers-6 | 107 s | 43.9 s, 26.4 s | 70.5% (46.2%) | 2 (20) |
| 2-speakers-7 | 119 s | 61.9 s, 46.1 s, 0.4 s | 84.9% (68.5%) | 3 (12) |
| 2-speakers-8 | 118 s | 50.6 s, 38.9 s | 74.6% (60.5%) | 2 (17) |
| 2-speakers-9 | 114 s | 52.5 s, 26.2 s | 73.9% (34.0%) | 2 (11) |
| 2-speakers-10 | 121 s | 49.9 s, 53.8 s | 80.0% (54.8%) | 2 (13) |

- **Coverage gain.** Against the shipped run, the Local speaker gains 8.6 points (shown) or 13.1 (time) with 1 Speaker, and 16.0 (shown) or 19.8 (time) with 2. The shown rule is the one the Benchmark's Coverage resembles; the app as built for #1031 gained 8.6 to 12.4.
- **Drift.** Each 2-speaker Clip was cut into 30 s quarters. In every quarter, every slot held at most 0.2 s in which only the other Speaker was talking. No slot in a 2-speaker Clip switched to the other Speaker late in a Clip. Overlap tables show 5 to 15 s of mixing, but that is time both Speakers talk at once, which Purity counts the same way. This check did not cover 1-speaker Clips, where the Speaker can still be split: in 1-speaker-5 the one Speaker took on two extra Local speakers (5.5 s and 1.2 s) late in the Clip.
- **Slots used.** No Clip used a fourth slot; the extra slots are a few seconds at most (5.5 s in 1-speaker-5) and mostly under 1.5 s.
- **2 phones.** Each Speaker stayed on one slot on each Phone, but the slot numbers can differ between Phones: in 2-speakers-7 and 2-speakers-9 the two Speakers are swapped between them. The second Phone's own Coverage is lower (52–71%) because it starts hearing later in 2-speakers-7, -8 and -9. Linking slots across Phones needs voiceprints, so the 2-phone Condition was not scored.

## Method and limits

- The single-Phone play uses the first Phone's beats from the Clip's one Stored model output, as the benchmark's 1-phone Condition does. The Reference is taken to be on the session clock.
- Voices counted are slots with any credited Turn; the shipped "total" sums Voices over a Condition's Clips.
- Throwaway scripts, not kept: they imported the Diarization benchmark's private Coverage helpers and the Stored model output reader, and are fully described above.
- **Not shown:** sessions longer than 2 minutes (an early decision record, since deleted, held that the Diarizer's memory "splits or swaps speakers over a long session", without a figure), more than 2 Speakers at once, and the Diarizer's limit of 8 Local speakers per Phone (its model card; our Stored model outputs carry 8 chances per frame).
