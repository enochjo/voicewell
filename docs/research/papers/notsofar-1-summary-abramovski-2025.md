# Summary of the NOTSOFAR-1 challenge: highlights and learnings

- **Authors, year:** Igor Abramovski, Alon Vinnikov, Shalev Shaer, Naoyuki Kanda, Xiaofei Wang, Amir Ivry, Eyal Krupka, 2025 (Microsoft)
- **Link:** <https://arxiv.org/abs/2501.17304>
- **Local copy:** [notsofar-1-summary-abramovski-2025.pdf](notsofar-1-summary-abramovski-2025.pdf)
- **Theme:** multi-device meetings and conversation facts
- **Read in full:** yes, 18 Dec 2026

## What they did

Microsoft's distant meeting transcription challenge, one device per meeting. Top systems diarized first, then separated, then recognised; runners-up picked channels and used DOVER-Lap.

## Key numbers

- tcpWER, multi-channel: winner 10.8, baseline 28.3. Single-channel: winner 22.2, baseline 41.4.
- DER was a weak predictor of final word error; "spatial information underused".

## Live or offline

Offline.

## What it means for Voicewell

Deciding who speaks first, then transcribing per person, won. One device per meeting, so it says nothing about phones joining each other.

## Not verified

Table 6 swaps the 10.8 and 22.2 figures relative to Tables 2–3 and the text.
