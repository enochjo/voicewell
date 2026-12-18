# Meeting transcription using virtual microphone arrays

- **Authors, year:** Takuya Yoshioka, Zhuo Chen, Dimitrios Dimitriadis, William Hinthorn, Xuedong Huang, Andreas Stolcke, Michael Zeng, 2019 (Microsoft, MSR-TR-2019-11)
- **Link:** <https://arxiv.org/abs/1905.02545>
- **Local copy:** [virtual-microphone-arrays-yoshioka-2019.pdf](virtual-microphone-arrays-yoshioka-2019.pdf)
- **Theme:** multi-device meetings and conversation facts
- **Read in full:** yes, 18 Dec 2026

## What they did

Laptops and phones in the room, aligned in software every 30 s. Channels are combined by a beamformer that needs no microphone positions, then each channel is recognised and words and speaker labels are voted on: ROVER over a sliding window live, confusion-network combination (CNC) offline. Speakers are attributed by voiceprints with enrolled people.

## Key numbers

- 5 internal meetings of 3–11 people, 3 of them on 7 separate consumer devices and 2 on a 7-microphone array treated as unsynchronised: average single device WER 27.0, speaker-attributed WER 34.4; live ROVER 24.2 / 27.2; offline CNC plus beamforming 22.3 / 26.7; headset microphones 14.4.
- Speaker-attributed WER by devices: 34.4 (1), 29.3 (3), 27.4 (5), 26.7 (7).
- DER (% of speech time, internal meetings): average channel 15.6 vs CNC 13.6; false alarms 3.3 → 2.4, speaker confusion 1.8 → 1.0 (44% relative), missed speech 10.5 → 10.2, mostly overlap. No speaker-error figure by device count.
- NIST RT-07 room microphones: going from 1 to 2 microphones with CNC but no beamforming made word error slightly worse (about 15.7 → 15.9); with beamforming, more microphones helped. The paper says CNC fails when inputs differ greatly in quality, unless they are weighted for it.

## Live or offline

Text and ROVER live; CNC offline.

## What it means for Voicewell

Combining devices helped words and speakers; speaker mix-ups fell most in relative terms (44%), though false alarms fell about as much in absolute terms. Devices of very different quality shouldn't get equal votes; the paper's own remedy is beamforming or weighting by quality. ADR 184's clearest-Phone rule is one such weighting.

## Not verified

Nothing flagged.
