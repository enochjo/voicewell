# Advances in online audio-visual meeting transcription

- **Authors, year:** Takuya Yoshioka, Igor Abramovski, et al., 2019 (Microsoft)
- **Link:** <https://arxiv.org/abs/1912.04979>
- **Local copy:** [online-av-meeting-transcription-yoshioka-2019.pdf](online-av-meeting-transcription-yoshioka-2019.pdf)
- **Theme:** multi-device meetings and conversation facts
- **Read in full:** yes, 18 Dec 2026

## What they did

One 7-microphone array plus a camera, streaming with a few seconds of delay. Continuous speech separation, then enrolled voiceprints combined with face and sound direction.

## Key numbers

- WER 18.7 with separation vs 22.3 with plain beamforming.
- Speaker-attributed WER only 1.0–1.6 points above WER on the gold set (2.0 on the extended set), with face, sound direction and voiceprints fused; adding voiceprints to face and direction cut it 11.6% relative with all attendees enrolled, 6.0% with half unknown.

## Live or offline

Yes, a few seconds.

## What it means for Voicewell

Known voices, with face and sound direction, anchor who is who well; voiceprints alone weren't tested. One device, so nothing on combining devices.

## Not verified

Nothing flagged.
