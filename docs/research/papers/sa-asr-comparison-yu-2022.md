# A comparative study on speaker-attributed automatic speech recognition in multi-party meetings

- **Authors, year:** Fan Yu, Zhihao Du, Shiliang Zhang, Yuxiao Lin, Lei Xie, 2022
- **Link:** <https://arxiv.org/abs/2203.16834>
- **Local copy:** [sa-asr-comparison-yu-2022.pdf](sa-asr-comparison-yu-2022.pdf)
- **Theme:** word-level speaker attribution
- **Read in full:** yes, 18 Dec 2026

## What they did

On AliMeeting (Mandarin), compares ways of attaching speakers to text. Baseline: a frame-level diarizer's turns matched to whole utterances in time order, extras dropped. WD-SOT: a small model reads each recognised character, the audio and the enrolled voiceprints of known speakers, scores each character against every voiceprint, and adds a context score over the whole utterance.

## Key numbers

- SD-CER (character error where each character must also have the right speaker): baseline 41.2, WD-SOT 36.8, joint separation and recognition 34.4. Speaker-blind error about 30.6.
- Context score: 37.9 → 36.8. Training on the recogniser's own output: 39.1 → 37.9.
- Dropping diarization turns shorter than 0.5 s helped by about 0.5–0.8 points, because short turns pulled in other speakers' words.

## Live or offline

Offline, with true sentence boundaries.

## What it means for Voicewell

Scoring each word against known voices with context beats plain time-matching by about 11% relative. Short turns are mostly noise, as our 91% figure found.

## Not verified

Nothing flagged.
