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
- DER 41–44% on DIHARD III sessions with 5 or more speakers; built for at most 4, it tracks the four most dominant.
- Tested on 90 s segments with a 15 s cache.

## Live or offline

Yes; past output is not revised, by our reading of its method (not stated outright).

## What it means for Voicewell

The speaker cache keeps each speaker in the same slot across chunks, the premise of ADR 186. Holding for a whole long session is our inference, not tested here.

## Not verified

Nothing flagged.
