# Recent trends in distant conversational speech recognition: a review of CHiME-7 and 8 DASR challenges

- **Authors, year:** Samuele Cornell, Christoph Boeddeker, Taejin Park, He Huang, et al., 2025
- **Link:** <https://arxiv.org/abs/2507.18161>
- **Local copy:** [chime-7-8-review-cornell-2025.pdf](chime-7-8-review-cornell-2025.pdf)
- **Theme:** multi-device meetings and conversation facts
- **Read in full:** partly: the last part was not read, 18 Dec 2026

## What they did

Several arrays spread round the room. Nearly every system picked channels by envelope variance; one grouped channels into virtual 5-microphone arrays.

## Key numbers

- Diarization error differs by more than 10% between microphones in CHiME-6.
- The baseline's DOVER-Lap across arrays was "significantly worse" and slower; it was replaced by choosing, per 5 s window, the channel with the most detected speech.
- Joint error rate correlates 0.93 with tcpWER; miscounting speakers carries through every later step.

## Live or offline

Offline.

## What it means for Voicewell

Choose, per stretch of time, which device to trust; don't vote finished labels across devices. Miscounting people is the failure that spreads.

## Not verified

Per-technique gains are shown only in figures in the parts read.
