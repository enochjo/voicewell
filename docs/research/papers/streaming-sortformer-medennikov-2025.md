# Streaming Sortformer: speaker cache-based online speaker diarization with arrival-time ordering

- **Authors, year:** Ivan Medennikov, Taejin Park, Weiqing Wang, He Huang, Kunal Dhawan, Jinhan Wang, Jagadeesh Balam, Boris Ginsburg, 2025 (NVIDIA)
- **Link:** <https://arxiv.org/abs/2507.18446>
- **Local copy:** [streaming-sortformer-medennikov-2025.pdf](streaming-sortformer-medennikov-2025.pdf)
- **Theme:** live diarization and label revision
- **Read in full:** yes, 18 Dec 2026

## What they did

One neural model emits up to 4 speakers in order of first arrival. A cache of the most telling past frames keeps each speaker in the same slot across the stream.

## Key numbers

- DIHARD III DER: 18.97 at 1.04 s latency, 19.32 at 0.32 s, against 21.39 offline.
- 41–44% on DIHARD meetings with 5 or more speakers.

## Live or offline

Yes; past output is never revised.

## What it means for Voicewell

The speaker cache is why one slot can stand for one person for a whole stream, the premise of ADR 184.

## Not verified

Nothing flagged.
