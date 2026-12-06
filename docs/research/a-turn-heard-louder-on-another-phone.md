# A better signal that two Temporary voices are one person

**Conclusion: the best signal is a turn's "louder twin": when a far Phone's Diarizer turn would start a new Temporary voice, but another Phone heard a turn over nearly the same stretch, louder, already credited to a voice, the far turn is that voice. Tried on the Quick look's Recorded hearings, crediting such a turn to its louder twin's voice, without adding the far turn's voiceprint to that voice, made every Scenario better: Typical table 50.1% → 47.8% of words wrong, Talking over each other 81.1% → 77.2%, Big table 61.5% → 60.6%, Short replies 55.8% → 50.2%, and 11 of the 12 clips better, one tied. How much the two turns must overlap matters: half-overlapping worked, a looser or stricter line lost the gain in one Scenario, so it needs checking on more clips. Adding the far turn's voiceprint to the voice as well wins more in three Scenarios (Typical table 45.6%) but breaks the Big table (67.1%), the same swing that sank joining by shared words. The other candidates are weaker. The best of them, two voices talking together on two Phones and never at once on one, fires for 21–52% of one person's pairs of voices but also for 2–7% of two people's pairs, and there are four to seven times more of those. Arrival time between two Phones does not tell people apart well enough: two different people land within 1 ms of each other a third of the time, while the Clock match leaves 0–8 ms of scatter. It is a small, free change on the Mac, and the next step is a spec for it, checked with `scripts/bench` before and after. It does not reach 40% on its own.**

Ticket: [A better signal that two Temporary voices are one person on two Phones](https://github.com/enochjo/voicewell/issues/521), on the map [#514](https://github.com/enochjo/voicewell/issues/514). 5 December 2026, main at `1038c28`. Measured on the Mac from the Quick look's Recorded hearings; no GPU was rented and nothing was paid for.

## The problem, in short

Each Phone's Diarizer finds **turns**: stretches where one of that Phone's speakers talks. When a word is first heard in a turn, the turn is credited to the Temporary voice whose voiceprint it sounds like (at least 0.38 alike), or else starts a new voice (ADR 121). A far Phone hears a person faintly and with the room's echo, so its voiceprint of them often sounds like nobody, and the far Phone's turn starts a **duplicate voice**. Since #512 and #513, a word two Phones keep at once is kept once, under the voice pooled from more turns. But words only the far Phone kept stay under the duplicate: 4–8.5 words in 100 said (PR #513). Joining two voices after they shared 2, 5 or 10 words merged different people too and moved Scenarios by up to 18 points (PR #513).

## How it was measured

The Quick look's 12 Test clips (first 3 of the Typical table, Talking over each other, the Big table and Short replies) were replayed exactly as `scripts/bench` plays them, in one Group, in the same order. The unchanged replay scores the same as the Bench on main to the tenth: 50.1%, 81.1%, 61.5%, 55.8%.

1. **Each signal, voice pair by voice pair.** At each clip's end, every two Temporary voices with kept words were paired. A pair is **one person** when the same person said most of both voices' words, by the Bench's own `who_said` (the Answer key's word nearest in time, the same word first); otherwise **two people**. For each candidate signal, the table counts how many pairs of each kind it fires for.
2. **Each turn's louder twin.** For every credited turn, the turn on another Phone, louder above its own Background noise level, that overlaps it most, measured as the smaller of the two shares each covers of the other ("mutual cover").
3. **The rule, replayed.** Before a beat's words are credited, each turn not yet credited that sounds like no voice is given the voice of its louder twin, if one has mutual cover of at least 0.5 and is already credited. The clips were then scored by the Bench's scorer, `score`.

## Each signal, pair by pair

Pairs it fires for, one person / two people, out of all pairs of that kind. A good signal fires for many of the first and few of the second. There are far more two-people pairs, so a small share of them is still many wrong joins.

| Signal | Typical table | Talking over each other | Big table | Short replies |
|---|---|---|---|---|
| Pairs, one person / two people | 31 / 170 | 78 / 355 | 177 / 654 | 21 / 153 |
| Pooled voiceprints at least 0.35 alike | 5 / 4 | 5 / 15 | 7 / 6 | 3 / 1 |
| 2 or more shared words (the same word, at the same time, on two Phones) | 7 / 7 | 10 / 17 | 34 / 8 | 8 / 9 |
| 5 or more shared words | 3 / 4 | 0 / 6 | 9 / 5 | 1 / 2 |
| Talking together on two Phones over half the quieter voice's talk | 16 / 14 | 31 / 39 | 39 / 22 | 14 / 18 |
| … and never talking at once on one Phone | 13 / 5 | 23 / 25 | 38 / 15 | 11 / 8 |
| Loudness on the two Phones rises and falls together (correlation 0.6 or more) | 4 / 7 | 6 / 19 | 4 / 16 | 2 / 9 |
| Never talking at once on one Phone (alone) | 28 / 159 | 70 / 339 | 176 / 643 | 18 / 142 |

- **Shared words** are the signal #513 tried. They fire for different people about as often as for one person in three Scenarios. Two people near each other who talk over each other share words on two Phones too, because a near Phone hears its own person and overhears the other.
- **Talking together, with no clash on one Phone** is the best pair signal, but in Talking over each other it is wrong as often as right.
- **Never talking at once on one Phone** is true of almost every pair, one person or two, so it only rules out a few joins. It is worth keeping as a veto, nothing more.
- **Loudness moving together** (the 20 ms levels each Phone sends) and **pooled voiceprints** fire rarely, and wrongly about as often as rightly.

## Each turn's louder twin

Turns that have a louder twin on another Phone, and how often both are one person's. "By time" asks who talks most over each turn in the Answer key. "By words" asks who said the words kept in each turn, so only turns with kept words on both sides count. "Two talking" counts only twins when two or more people talk then, the hard case.

| Scenario | Turns with a twin (mutual cover ≥ 0.5) | One person, by time | One person, by words | By words, two talking |
|---|---|---|---|---|
| Typical table | 443 | 99% | 58 of 61 | 36 of 39 |
| Talking over each other | 690 | 95% | 57 of 69 | 46 of 57 |
| Big table | 388 | 97% | 36 of 44 | 16 of 24 |
| Short replies | 488 | 99% | 55 of 62 | 39 of 44 |

When one person talks alone, a far Phone's turn over the same stretch as a near Phone's louder turn is that person's almost always. When two talk at once it is wrong more often, most of all at the Big table, where Phones sit between many people. The voice a twin passes on also counts for more than one turn: it decides where later words go.

## The rule, replayed

Words wrong, the Bench's headline, each Scenario's 3 clips together. "Wrong person" is words wrong minus words wrong whoever said them. "Voice changes" are shown lines' voice changes per 100 Saved lines.

| Variant | Typical table | Talking over each other | Big table | Short replies |
|---|---|---|---|---|
| Today | 50.1% (wrong person 17.4, voice changes 7.6) | 81.1% (25.9, 14.8) | 61.5% (30.6, 7.3) | 55.8% (23.1, 7.7) |
| **Louder twin, voiceprint not pooled** | **47.8%** (15.3, 7.6) | **77.2%** (22.5, 11.5) | **60.6%** (29.4, 7.4) | **50.2%** (17.9, 9.2) |
| Louder twin, voiceprint pooled | 45.6% (14.1, 8.0) | 74.1% (18.1, 15.1) | 67.1% (36.1, 9.0) | 49.9% (17.3, 6.6) |
| Louder twin, also over a voice it sounds like | 44.0% (11.3, 11.3) | 80.1% (23.4, 32.9) | 66.3% (36.4, 11.4) | 53.5% (21.5, 10.1) |
| Louder twin, not pooled, mutual cover ≥ 0.3 | 46.9% (14.4, 7.7) | 75.7% (21.6, 9.0) | 63.0% (30.9, 8.6) | 50.1% (17.0, 9.2) |
| Louder twin, not pooled, mutual cover ≥ 0.7 | 48.1% (15.6, 7.6) | 77.7% (22.9, 11.2) | 60.3% (29.0, 9.0) | 55.7% (22.6, 6.8) |

Per clip, words wrong, today → louder twin, not pooled:

| Scenario | Clip 1 | Clip 2 | Clip 3 |
|---|---|---|---|
| Typical table | 70.0 → 68.8 | 48.0 → 42.8 | 36.1 → 35.8 |
| Talking over each other | 79.2 → 74.1 | 90.4 → 84.3 | 74.9 → 74.2 |
| Big table | 57.8 → 55.1 | 55.7 → 55.4 | 71.7 → 72.0 |
| Short replies | 35.6 → 35.0 | 62.5 → 53.6 | 69.1 → 62.3 |

- **Not pooling is what makes it safe.** A far turn's voiceprint sounds unlike its person; that is why it made a duplicate. Pooled into the person's voice, it drags that voice towards the room's echo and other people, and the voice then pulls in other people's turns and joins other voices. In the Big table that cost 5.6 points. Credited without pooling, the far turn's words go to the right voice and the voice still sounds like its person.
- **How much the two turns must overlap matters.** At a mutual cover of 0.5 every Scenario gains. At 0.3 one Big table clip goes from 71.7% to 80.9%; at 0.7 the Short replies gain disappears. 0.5 was the middle of three values tried, not tuned, but on 3 clips a Scenario it could still be luck: a spec should check it on more clips before trusting it.
- **Overriding a voice the turn already sounds like** helps the Typical table most but triples voice changes in Talking over each other and breaks the Big table. Not worth it.
- **Short replies credited to their speaker** moved by one or two replies either way on these clips (14 in the Typical table), too few to read.
- **It doesn't reach 40%.** The Typical table gains about 2 points. What is left is hearing (about 33% wrong whoever said them, PR #513) and the cases where the far Phone's turn has no louder twin: the person is heard only on the far Phone, or the near Phone's turn hasn't been credited yet.

## Arrival time between two Phones

Sound reaches a nearer Phone sooner, about 3 ms sooner for each metre. If each person had their own delay between two Phones, it could link their turns. On the same 12 clips' audio, the delay between Phone 1 and each other Phone was measured with GCC-PHAT (the Clock match's method) over every stretch of at least 1 s that one person says alone, with the made-up clock offsets and drifts removed exactly, so better than a live Clock match could.

| Two stretches on the same two Phones within … | 0.5 ms | 1 ms | 2 ms | 5 ms |
|---|---|---|---|---|
| One person (42 pairs of stretches) | 95% | 95% | 95% | 98% |
| Two people (308 pairs) | 19% | 29% | 48% | 81% |

Even with perfect clocks, two people sit at the same delay within 1 ms nearly a third of the time, since many seats are about as far from both Phones. A live Clock match leaves 0–8 ms of scatter (`clock-match-on-test-clips.md`, `clock-match-on-real-phones.md`), where the two can't be told apart at all. Paderborn found the same: delay identifies a seat, not a person, and collapses when people move (Cord-Landwehr et al. 2025). Hitachi avoided delay across unsynchronised devices for this reason (Horiguchi et al. 2020). The Recorded hearings keep no audio, so trying it on the Bench would also need a GPU remake. Not worth pursuing.

## What published systems do

Few systems cluster speakers on each device and then match them, as Voicewell does (`one-person-on-several-devices-in-published-systems.md`). The ones that do:

- **Matching by talking time** (DOVER, Stolcke and Yoshioka 2019; DOVER-Lap, Raj et al. 2021): each device's speakers are mapped onto the others' by when they talk, over the whole meeting, then voted. On Microsoft's 7-device meetings it came within a tenth of a point of the best device's speaker error (3.10% against 3.00%; average device 6.07%). It is offline and has a whole meeting of evidence. The louder twin is the same idea, turn by turn and live.
- **Loudness between devices** (Horiguchi et al. 2020): each device's loudness, relative to the others, is added to the voiceprints, because voiceprints weaken with distance; with 11 devices it cut character errors from 33.5% to 28.4%. The louder twin uses loudness the same way, to say which Phone's voiceprint to trust.
- **Voiceprints from the best channel only** (the CHiME-7 DASR baseline, Cornell et al. 2023): clustering runs on the channel with the most speech, not on every channel, giving 40% DER against 52% for fusing all channels. The authors note the limit: with two people at once, one channel can't be best for both. Not pooling far turns is this rule for voiceprints.
- **Never at once** (Kinoshita et al. 2021; BN and K 2026): speakers heard at the same time on one device are never merged. It helped in clustering on phone calls; the 2026 cross-room study found it helped only once duplicate speech across rooms was removed first.

## What each is likely to win

| Signal | Tried on the Quick look? | Likely win | Risk |
|---|---|---|---|
| **Louder twin, not pooled** | Yes, replayed | 1–6 points of words wrong in every Scenario | Two people talking at once near two Phones; sensitive to how much the turns must overlap |
| Louder twin, pooled | Yes | More in three Scenarios | Big table 5.6 points worse: pollutes voices |
| Shared words | Yes (PR #513, and here) | None reliable | Merges neighbours who talk over each other |
| Talking together, no clash | Pairs only | Maybe as a later join | Wrong as often as right when people talk over each other |
| Loudness moving together | Pairs only | None | Fires rarely, wrong about as often as right |
| Voiceprints from the loudest Phone only | As "not pooled" | Part of the louder-twin win | — |
| Arrival time | Audio only | None | People at similar distances; Clock match scatter |

## Limits

- **3 clips a Scenario.** A few points is a tie (map #514). The louder twin's case rests on every Scenario moving the same way, 11 of 12 clips better, not on the size of any one gain.
- **The pair table is a picture at each clip's end,** after today's joins. Live, a join is decided earlier on less.
- **Who a voice or turn is** comes from the words kept in it; turns with no kept words fall back to who talks most then.
- The rule was patched in for measuring, in `_settle_close_calls`, before the beat's words are credited, not written as code to keep. A spec should place it where a turn is credited (`Transcript.take`), and say what happens when the twin's voice is later joined.
- The scripts were throwaway, in `/tmp`, and are not kept.

## Sources

- Stolcke, Yoshioka. *DOVER: A Method for Combining Diarization Outputs.* ASRU 2019. https://arxiv.org/abs/1909.08090
- Raj et al. *DOVER-Lap: A Method for Combining Overlap-aware Diarization Outputs.* SLT 2021. https://arxiv.org/abs/2011.01997
- Horiguchi, Fujita, Nagamatsu. *Utterance-Wise Meeting Transcription System Using Asynchronous Distributed Microphones.* 2020. https://arxiv.org/abs/2007.15868
- Cornell et al. *The CHiME-7 DASR Challenge.* 2023. https://arxiv.org/abs/2306.13734
- Cord-Landwehr, Gburrek, Deegen, Haeb-Umbach. *Spatio-spectral diarization of meetings by combining TDOA-based segmentation and speaker embedding-based clustering.* Interspeech 2025. https://arxiv.org/abs/2506.16228
- Kinoshita et al. *Advances in integration of end-to-end neural and clustering-based diarization.* Interspeech 2021. https://arxiv.org/abs/2105.09040
- BN, K. *Unsupervised Cross-device Speaker Diarization and Linking Through Spatiotemporal Structure.* 2026. https://arxiv.org/abs/2610.15978
- Yoshioka et al. *Meeting Transcription Using Asynchronous Distant Microphones.* Interspeech 2019. https://arxiv.org/abs/1905.02545
