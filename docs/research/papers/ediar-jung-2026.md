# eDIAR: training-free open-speaker streaming diarization for long meetings and large archives via e-means

- **Authors, year:** Kyudan Jung, Jihwan Kim, Minwoo Lee, Eunji Shin, et al., 2026
- **Link:** <https://arxiv.org/abs/2611.18529>
- **Local copy:** [ediar-jung-2026.pdf](ediar-jung-2026.pdf)
- **Theme:** live diarization and label revision
- **Read in full:** yes, apart from the last pages, 18 Dec 2026

## What they did

Runs NVIDIA's 8-slot streaming diarizer (Nemotron 3) as usual. Only once all 8 slots are used (each active at least 2 s) is a slot split into 2–4 sub-speakers by a fast clustering method (e-means); a split needs each part to hold at least 2 s or 3% of the slot's solo speech, whichever is larger. Changing the 2 s to 1 s or 4 s changed nothing. After every 0.72 s chunk it re-clusters the last 90 s; a label can change until it is 10 s old.

## Key numbers

- DER at 1.04 s latency, first shown → after revision: VoxConverse 5.9 → 5.8; AMI 9.2 → 9.1; ICSI 27.5 → 27.4; LibriSpeech (many speakers) 18.5 → 16.4.
- Re-clustering window on LibriSpeech: 30 s 18.6, 90 s 16.4, 180 s 16.2. Revision horizon: 3 s 16.7, 30 s 16.2.
- Labels arrive 0.70–0.83 s after the speech on average (two LibriSpeech clips through a live server), 1.0 s at the 95th percentile.
- On VoxConverse, AMI and ICSI every revision horizon gives the same DER; test sessions are cropped to about 7–8 minutes.

## Live or offline

Yes.

## What it means for Voicewell

It trusts the same Diarizer's slots we will (ADR 186) and only intervenes once all 8 slots are in use, which is the remedy if our slot limit ever matters. Revision buys little within the slots' range: nothing on the real corpora, and a 3 s horizon got most of the gain only on synthetic many-speaker LibriSpeech. Flicker is not measured.

## Not verified

Nothing flagged.
