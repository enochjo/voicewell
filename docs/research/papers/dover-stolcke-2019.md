# DOVER: a method for combining diarization outputs

- **Authors, year:** Andreas Stolcke, Takuya Yoshioka, 2019 (Microsoft)
- **Link:** <https://arxiv.org/abs/1909.08090>
- **Local copy:** [dover-stolcke-2019.pdf](dover-stolcke-2019.pdf)
- **Theme:** multi-device meetings and conversation facts
- **Read in full:** yes, 18 Dec 2026

## What they did

Diarize each channel separately, match speaker labels across channels by least disagreement, then take a weighted vote per stretch of time.

## Key numbers

- Project Denmark with voiceprint speaker ID, speaker error: worst channel 2.18, average 1.86, best 1.42, DOVER 1.20.
- With voiceprint clustering: average 11.06, best 8.82, DOVER 8.70.

## Live or offline

Offline, by our reading; not stated.

## What it means for Voicewell

Joining finished per-device labels is at best as good as the best single device. ADR 184 combines Phones per moment instead.

## Not verified

Nothing flagged.
