# DOVER: a method for combining diarization outputs

- **Authors, year:** Andreas Stolcke, Takuya Yoshioka, 2019 (Microsoft)
- **Link:** <https://arxiv.org/abs/1909.08090>
- **Local copy:** [dover-stolcke-2019.pdf](dover-stolcke-2019.pdf)
- **Theme:** multi-device meetings and conversation facts
- **Read in full:** yes, 18 Dec 2026

## What they did

Diarize each channel separately, match speaker labels across channels by least disagreement, then take a rank-weighted vote per stretch of time. The channels are leave-one-out beamformed streams from one meeting's microphones, close in quality, not separate devices of different quality.

## Key numbers

- Project Denmark with voiceprint speaker ID, speaker error: worst channel 2.18, average 1.86, best (picked by an oracle that knows the answers) 1.42, DOVER 1.20.
- With voiceprint clustering: average 11.06, oracle best 8.82, DOVER 8.70.
- DOVER beat the average channel every time and the oracle-best channel in 3 of 4 Denmark rows; on NIST RT-07 it fell short of the oracle best (for example 10.39 vs 8.41).

## Live or offline

Offline, by our reading; not stated.

## What it means for Voicewell

Voting finished per-channel labels beats a typical channel and often the best one, and avoids betting on a bad channel. It was not tested on devices of unequal quality.

## Not verified

Nothing flagged.
