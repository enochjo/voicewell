# DOVER-Lap: a method for combining overlap-aware diarization outputs

- **Authors, year:** Desh Raj, Leibny Paola Garcia-Perera, Zili Huang, Shinji Watanabe, Daniel Povey, Andreas Stolcke, Sanjeev Khudanpur, 2020
- **Link:** <https://arxiv.org/abs/2011.01997>
- **Local copy:** [dover-lap-raj-2020.pdf](dover-lap-raj-2020.pdf)
- **Theme:** multi-device meetings and conversation facts
- **Read in full:** yes, 18 Dec 2026

## What they did

Overlap-aware voting, with labels matched globally across all systems.

## Key numbers

- LibriCSS, 7 channels of one array, DER: average channel 9.40, oracle-best channel 9.11, beamforming 9.33, DOVER-Lap 9.02; missed speech rose from about 2.6 to 3.6, while false alarms (0.96 → 0.66) and confusion (5.86 → 4.76) fell against beamforming.
- Combining different diarizers: best single 7.4 vs combined 5.4.

## Live or offline

Offline.

## What it means for Voicewell

Voting across channels of one device slightly beats even the oracle-best channel and is competitive with beamforming; its larger gains come from combining different systems. Several separate devices were not tested.

## Not verified

Nothing flagged.
