# Which voiceprint model tells Voicewell's speakers apart: WeSpeaker ResNet34 or SpeechBrain ECAPA

**Conclusion: WeSpeaker ResNet34-LM, on every measure. It is more accurate at every length, every distance and in every scenario. At the same "same person" line it names the wrong person about half as often as ECAPA. It also costs the same to run. A 2 s solo stretch heard by any Phone in the room, compared with a 5 s voice sample, is named right 75% of the time and wrong 0.2% of the time; the rest stay unsure. At 3 s that is 84% right and none wrong. Set the "same person" line at a cosine similarity of about 0.38 (only 1 in 500 comparisons with a wrong person passes). Then tune it on the Bench. The Test clips were enough: no rental was needed. The weak spot is other tables' chatter: in the Noisy room about half of all stretches stay unsure.**

Measured for issue #225 on map #228, 30 November 2026, on the Mac with throwaway scripts that are not kept.

## What was measured

- **Clips.** Test clip set `20ac32aa…` (180 clips, 6 Scenarios, 2 minutes each, 8–12 people and 6–8 Phones at a table, rooms simulated with echo by pyroomacoustics). It holds 131 different AMI people from 35 meetings.
- **Voice sample on joining.** Stood in for by each person's longest turn in their AMI meeting that no clip uses, cut to 5 s (and 3 s), from their own headset. A headset is close to a phone held to read one sentence, but cleaner. **[inferred]** A real sample read into a phone will be a little worse.
- **Test stretches.** For each person in each clip, up to 2 of their lines, at the longest moment no one else at the table speaks (other tables, music and noise stay in). Each is taken from 3 Phones (nearest, middle, farthest) at 1, 1.5, 2 and 3 s, using each Phone's own clock. In all, 16,086 stretches.
- **Trials.** Each stretch is compared with the voice sample of every person at its table, 8–12 comparisons, one of them right. The "same person" line is set on the even-numbered clips and judged on the odd ones, so it is never tuned on what it is judged by.
- **Named right / wrong / unsure.** The best-matching person is named if the match clears the line, otherwise the stretch stays unsure ("someone near Ana").
- **Equal error rate.** The error rate at the setting where wrongly merging and wrongly splitting are equally common. Lower is better.

## Results

### With the line set at 1 wrong-person comparison in 100

5 s voice sample, odd-numbered clips:

| Stretch | WeSpeaker: equal error / right / wrong / unsure | ECAPA: equal error / right / wrong / unsure |
|---|---|---|
| 1 s | 14.0% / 67.7% / 2.7% / 29.7% | 16.4% / 58.2% / 3.4% / 38.4% |
| 1.5 s | 9.8% / 79.4% / 1.6% / 18.9% | 11.8% / 73.2% / 2.8% / 24.0% |
| 2 s | 8.4% / 84.1% / 1.2% / 14.8% | 9.5% / 79.1% / 2.4% / 18.5% |
| 3 s | 6.4% / 90.0% / 0.5% / 9.4% | 7.3% / 86.9% / 1.6% / 11.5% |

A 3 s voice sample instead of 5 s costs WeSpeaker 2–5 points of "right", mostly into "unsure".

### Keeping voices apart when unsure: a stricter line

WeSpeaker, 5 s voice sample:

| Line (cosine) | Wrong-person comparisons that pass | 1 s right / wrong | 2 s right / wrong | 3 s right / wrong |
|---|---|---|---|---|
| ~0.30 | 1 in 100 | 67.7% / 2.7% | 84.1% / 1.2% | 90.0% / 0.5% |
| ~0.33 | 1 in 200 | 61.4% / 1.3% | 80.6% / 0.7% | 87.8% / 0.4% |
| **~0.38** | **1 in 500** | **54.1% / 0.8%** | **74.9% / 0.2%** | **84.2% / 0.0%** |

The line sits a little higher for longer stretches (0.34 at 1 s to 0.40 at 3 s at 1 in 500). ECAPA's lines sit lower (0.31–0.34). At 1 in 500, ECAPA still names 0.5–0.8% wrong and gets 5–11 points fewer right.

### By distance and Scenario

2 s stretches, 5 s voice sample, line at 1 in 100:

| | WeSpeaker right / wrong / unsure | ECAPA right / wrong / unsure |
|---|---|---|
| Nearest Phone | 88.8 / 0.8 / 10.3 | 84.7 / 2.2 / 13.2 |
| Farthest Phone | 80.2 / 1.2 / 18.7 | 75.0 / 2.7 / 22.3 |
| Under 1 m | 90.3 / 0.6 / 9.1 | 86.6 / 1.7 / 11.7 |
| Over 2 m | 83.0 / 1.5 / 15.5 | 76.7 / 2.0 / 21.3 |
| Typical table | 93.3 / 1.0 / 5.8 | 87.8 / 2.9 / 9.3 |
| No Phone nearby | 94.7 / 0.3 / 5.0 | 90.0 / 1.0 / 9.0 |
| Talking over each other | 89.8 / 1.7 / 8.5 | 82.7 / 2.0 / 15.3 |
| Echoey room | 88.1 / 0.7 / 11.2 | 82.8 / 3.3 / 13.9 |
| Big table | 87.8 / 1.3 / 10.9 | 85.6 / 1.9 / 12.5 |
| **Noisy room** | **47.7 / 2.2 / 50.2** | **42.3 / 3.6 / 54.1** |

- **Distance hurts, but less than feared.** The far Phone loses 9 points of "right" against the nearest, mostly to "unsure", not to wrong names. **[inferred]** Choosing the nearest-sounding Phone for the voiceprint (as for transcribing) gets the better row.
- **Other tables' chatter is the real problem.** In the Noisy room the equal error rate is 22% against 3–7% elsewhere. With the strict line that shows up as "unsure", which the owner's rule already accepts.

### Joining two unnamed voices

Two stretches at one table, from different lines and any Phones, compared with each other (no voice sample). The line is set on the even clips at 1 wrong join in 100:

| Each stretch | WeSpeaker: equal error / same person missed | ECAPA: equal error / same person missed |
|---|---|---|
| 1.5 s | 15.0% / 41% | 18.0% / 47% |
| 2 s | 12.2% / 27% | 13.2% / 33% |
| 3 s | 9.5% / 19% | 10.5% / 23% |

Two short unnamed stretches are much harder to match than a stretch and a voice sample. **[inferred]** Joining unnamed voices should compare each voice's pooled speech (many seconds), not single stretches, and only then use a strict line.

## Cost

- **Mac, measured.** About 14 ms of computer time per second of speech on 3 Mac cores, for either model.
- **GPU, from the earlier research note** (`voice-by-sound.md`). WeSpeaker ResNet34 does about 4.6 GFLOPs per second of speech. The Diarizer does 131 per Phone second. **[inferred]** Even a voiceprint of every second of every one of 10 Phones is about 3.5% of the Diarizer's work. The real need is far less: one voiceprint per turn, refreshed every second or two. Not enough to change how many Phones a Card holds.
- **Download and licence.** 26.6 MB, CC BY 4.0 (credit the source), plain PyTorch, so it can be copied in with no new library. ECAPA is 83 MB, Apache 2.0, and needs the SpeechBrain library at every GPU start.

**[inferred]** No rental was needed to choose. The first Bench rental after it is built should confirm the GPU time.

## Limits of this measurement

- English AMI speech only, in simulated rooms. Real phones' sound processing is not simulated.
- The voice sample is a clean headset stretch, not a sentence read into a phone.
- Stretches are solo at the table. Speech overlapped by someone at the same table was not tested; the turn finder should not ask for a voiceprint there.
- Plain cosine scores, no score normalisation. **[inferred]** A cohort normalisation, or a line that depends on the stretch's length and noise, could lift "right" further; worth a Bench try.
- CAM++ and ReDimNet-B2, which score better on paper (`voice-by-sound.md`), were not tried. They are the next step if ResNet34 falls short on the Bench.
