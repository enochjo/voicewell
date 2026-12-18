# Meeting transcription using virtual microphone arrays

- **Authors, year:** Takuya Yoshioka, Zhuo Chen, Dimitrios Dimitriadis, William Hinthorn, Xuedong Huang, Andreas Stolcke, Michael Zeng, 2019 (Microsoft, MSR-TR-2019-11)
- **Link:** <https://arxiv.org/abs/1905.02545>
- **Local copy:** [virtual-microphone-arrays-yoshioka-2019.pdf](virtual-microphone-arrays-yoshioka-2019.pdf)
- **Theme:** multi-device meetings and conversation facts
- **Read in full:** yes, 18 Dec 2026

## What they did

Laptops and phones in the room, aligned in software every 30 s. Channels are combined by a beamformer that needs no microphone positions, then each channel is recognised and words and speaker labels are voted on: ROVER over a sliding window live, confusion-network combination (CNC) offline. Speakers are attributed by voiceprints with enrolled people.

## Key numbers

- 7 devices, 5 internal meetings of 3–11 people: average single device WER 27.0, speaker-attributed WER 34.4; live ROVER 24.2 / 27.2; offline CNC plus beamforming 22.3 / 26.7; headset microphones 14.4.
- Speaker-attributed WER by devices: 34.4 (1), 29.3 (3), 27.4 (5), 26.7 (7).
- DER: average channel 15.6 vs CNC 13.6; speaker confusion 1.8 → 1.0. Missed speech (10.2%) is almost all overlap.
- NIST RT-07: going from 1 to 2 microphones without beamforming made results worse.

## Live or offline

Text and ROVER live; CNC offline.

## What it means for Voicewell

"Two ears, one word stream" is their design. Its main gain was fewer mix-ups, our 2-Phone problem. Phones of very different quality must not get equal votes, which is why ADR 184 takes each moment from the clearest Phone.

## Not verified

Nothing flagged.
