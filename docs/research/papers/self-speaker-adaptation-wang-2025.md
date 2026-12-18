# Speaker targeting via self-speaker adaptation for multi-talker ASR

- **Authors, year:** Weiqing Wang, Taejin Park, Ivan Medennikov, et al., 2025 (NVIDIA)
- **Link:** <https://arxiv.org/abs/2506.22646>
- **Local copy:** [self-speaker-adaptation-wang-2025.pdf](self-speaker-adaptation-wang-2025.pdf)
- **Theme:** word-level speaker attribution
- **Read in full:** yes, 18 Dec 2026

## What they did

One recogniser copy runs per speaker, each given Streaming Sortformer's activity track for its speaker through a small injected layer, so its words belong to that speaker by construction.

## Key numbers

- cpWER streaming at 1120 ms: LibriSpeechMix 2 speakers 5.2, 3 speakers 9.8. Real calls (CH109): 26.21 vs 27.38 for a streaming chain of separate diarizer and recogniser.
- Latency on 2-speaker mixes: 80 ms gives 8.3, 2720 ms gives 4.6.

## Live or offline

Yes, 80 ms to 2.7 s.

## What it means for Voicewell

The closest published streaming design, but it means fine-tuning a recogniser for it, and compute grows with speakers. Its gain over a modular chain on real audio is about 4% relative.

## Not verified

Whether the diarizer input is soft or binarised isn't stated outright; its definition implies soft chances.
