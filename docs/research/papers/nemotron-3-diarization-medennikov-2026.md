# Nemotron 3 Diarization: advancing the accuracy–efficiency frontier in streaming speaker diarization

- **Authors, year:** Ivan Medennikov, Taejin Park, Tatiana Timofeeva, et al., 2026 (NVIDIA)
- **Link:** <https://arxiv.org/abs/2611.12246>
- **Local copy:** [nemotron-3-diarization-medennikov-2026.pdf](nemotron-3-diarization-medennikov-2026.pdf)
- **Theme:** live diarization and label revision
- **Read in full:** yes, 18 Dec 2026

## What they did

The Diarizer Voicewell runs. It extends Streaming Sortformer from 4 to 8 speakers, kept in order of first arrival by a speaker cache, and trains on real conversations plus simulated mixes of 1–8 speakers.

## Key numbers

- DIHARD III DER 12.73 at 30.4 s latency and 13.55 at 0.32 s; across all its test sets short latency costs 0.8–3.5 points.
- Not from the paper: the model card for `nvidia/Nemotron-3-Diarization` says it "handles up to eight speakers", its output is `[T, 8]` per-frame chances, and "the eight speaker channels are ordered by the speakers' arrival time". Our Stored model outputs, made at the pinned revision, carry 8 chances per frame.

## Live or offline

Yes; we run it in `low_latency` mode (1.04 s).

## What it means for Voicewell

Each Phone can keep up to 8 Local speakers. ADR 186 accepts that limit. The paper doesn't test slot stability over long sessions.

## Not verified

Nothing flagged.
