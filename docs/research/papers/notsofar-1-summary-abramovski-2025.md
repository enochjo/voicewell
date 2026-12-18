# Summary of the NOTSOFAR-1 challenge: highlights and learnings

- **Authors, year:** Igor Abramovski, Alon Vinnikov, Shalev Shaer, Naoyuki Kanda, Xiaofei Wang, Amir Ivry, Eyal Krupka, 2025 (Microsoft)
- **Link:** <https://arxiv.org/abs/2501.17304>
- **Local copy:** [notsofar-1-summary-abramovski-2025.pdf](notsofar-1-summary-abramovski-2025.pdf)
- **Theme:** multi-device meetings and conversation facts
- **Read in full:** yes, 18 Dec 2026

## What they did

Microsoft's distant meeting transcription challenge. Each meeting was recorded by several devices at once, but each track's systems process one device (one stream or one array). Top systems diarized first, then separated, then recognised; runners-up picked channels and used DOVER-Lap.

## Key numbers

- tcpWER, multi-channel: winner 10.8, baseline 28.3. Single-channel: winner 22.2, baseline 41.4.
- DER looked a "less reliable predictor" of final word error, from one team's numbers, which the authors call too thin for firm conclusions. Systems were "underutilizing the spatial information".
- No enrolled voices: speakers are anonymous and counted by the system.

## Live or offline

Offline.

## What it means for Voicewell

Deciding who speaks first, then transcribing per person, won, though the authors say better recognisers may explain much of it. Systems use one device at a time, so it says nothing about phones joining each other, nor about known voices.

## Not verified

Table 6 swaps the 10.8 and 22.2 figures relative to Tables 2–3 and the text.
