# Towards word-level end-to-end neural speaker diarization with auxiliary network (WEEND)

- **Authors, year:** Yiling Huang, Weiran Wang, Guanlong Zhao, Hank Liao, Wei Xia, Quan Wang, 2023 (Google)
- **Link:** <https://arxiv.org/abs/2309.08489>
- **Local copy:** [weend-word-level-diarization-huang-2023.pdf](weend-word-level-diarization-huang-2023.pdf)
- **Theme:** word-level speaker attribution
- **Read in full:** yes, 18 Dec 2026

## What they did

A side output on a recogniser with a causal encoder gives each word a speaker label (up to 8, numbered by first speaking), with no clustering and no enrollment. Baseline: a turn-based diarizer, each word given the speaker overlapping it most.

## Key numbers

- WDER (share of words with the wrong speaker), wins on 2-speaker 30 s clips: Callhome 13.6 → 9.3; Fisher 8.6 → 3.8.
- 2 speakers hold up to about 5 minutes (Callhome at 120 s 10.5 → 8.9), but full 10-minute Fisher is worse: 3.6 → 8.0.
- Real 3–4 speaker meetings lose, already at 60 s (AMI 6.7 → 13.3): AMI full 8.7 → 50.0; AMI 4 speakers at 120 s 9.3 → 20.8. The authors blame too little in-domain training data (80 h).

## Live or offline

The encoder is causal, but no latency or streaming results are given.

## What it means for Voicewell

Per-word labels from one end-to-end model broke down on real meetings of 3–4 people, and on 10-minute calls. Not a fit for our sessions.

## Not verified

Nothing flagged. The paper gives no rule for words with no overlapping turn.
