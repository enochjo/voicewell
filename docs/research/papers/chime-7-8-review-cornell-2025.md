# Recent trends in distant conversational speech recognition: a review of CHiME-7 and 8 DASR challenges

- **Authors, year:** Samuele Cornell, Christoph Boeddeker, Taejin Park, He Huang, et al., 2025
- **Link:** <https://arxiv.org/abs/2507.18161>
- **Local copy:** [chime-7-8-review-cornell-2025.pdf](chime-7-8-review-cornell-2025.pdf)
- **Theme:** multi-device meetings and conversation facts
- **Read in full:** yes, 18 Dec 2026 (re-checked in full; an earlier pass stopped before the end)

## What they did

Several arrays spread round the room (CHiME-6, DiPCo, Mixer 6; NOTSOFAR-1 is one array). Nearly every system dropped weak channels up front by envelope variance; one grouped channels into virtual 5-microphone arrays. Most top systems combined channels by ensembling, including DOVER-Lap (STCON and NTT among them).

## Key numbers

- Diarization error can differ by more than 10% between microphones in CHiME-6.
- In the organisers' baseline, an experiment with DOVER-Lap across channels was "significantly worse" on CHiME-6 and slower than its choice, per 5 s window, of the channel with the most detected speech. No numbers are given, and other scenarios weren't tried.
- Jaccard error rate (JER) correlates 0.93 with tcpWER across teams' best systems (DER 0.88), because it counts speaker-counting errors better; among the top 4 systems the link is weak. Miscounting speakers compounds through every later step.

## Live or offline

Offline.

## What it means for Voicewell

No clear verdict on combining devices: the baseline found per-window channel choice better than voting, but the strongest teams still voted with DOVER-Lap, and the review calls multi-channel diarization "largely unexplored". Miscounting people is the failure that spreads.

## Not verified

The DOVER-Lap versus channel-choice comparison has no numbers.
