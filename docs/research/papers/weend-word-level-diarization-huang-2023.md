# Towards word-level end-to-end neural speaker diarization with auxiliary network (WEEND)

- **Authors, year:** Yiling Huang, Weiran Wang, Guanlong Zhao, Hank Liao, Wei Xia, Quan Wang, 2023 (Google)
- **Link:** <https://arxiv.org/abs/2309.08489>
- **Local copy:** [weend-word-level-diarization-huang-2023.pdf](weend-word-level-diarization-huang-2023.pdf)
- **Theme:** word-level speaker attribution
- **Read in full:** yes, 18 Dec 2026

## What they did

A side output on a streaming recogniser gives each word a speaker label (up to 8, numbered by first speaking), with no clustering and no enrollment. Baseline: a turn-based diarizer, each word given the speaker overlapping it most.

## Key numbers

- WDER (share of words with the wrong speaker), wins on 2-speaker 30 s clips: Callhome 13.6 → 9.3; Fisher 8.6 → 3.8.
- Loses badly on long audio and 3+ speakers: AMI full 8.7 → 50.0; AMI 4 speakers at 120 s 9.3 → 20.8.

## Live or offline

The encoder is causal, but no latency or streaming results are given.

## What it means for Voicewell

Per-word labels from one end-to-end model break down past about 2 minutes and 3 speakers. Not a fit for our sessions.

## Not verified

Full-length Fisher (3.6 → 8.0) was read with only partial confidence.
