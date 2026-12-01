# 77. The Diarizer finds turns, and each turn is credited to a voice by how it sounds

**Status:** Today's approach, open to change by a new ADR (ADR 61). It replaces ADR 18, except its choice of Diarizer, which the owner fixed.

The Diarizer is NVIDIA's Nemotron 3 Diarization, pinned and run as ADR 18 says, and it still follows every Phone without gaps, one stream per Recording (ADR 36). But it only finds **turns**: where one speaker starts talking on a Phone and stops. Its speakers belong to one Phone's audio, so they tell the Transcript only where one turn ends and the next begins, never who is talking.

Who is talking comes from the voice. Every turn carries a voiceprint from WeSpeaker ResNet34-LM (`docs/research/voiceprint-models-on-test-clips.md`), which compares across Phones. When a word is first heard in a turn, the turn is credited to the Temporary voice whose voiceprint is likeliest its own, if they are at least 0.38 alike. That is the likeness at which 1 in 500 comparisons with someone else passes, measured in that note. Otherwise the turn starts a voice of its own. A voice's voiceprint is all its turns' voiceprints pooled, so it grows steadier the more the person talks. So one person heard by several Phones, at once or one after another, is one Temporary voice, and two people on one Phone are two.

Linking each Phone's Diarizer speakers into Temporary voices by when they talk is deleted. A Saved line is still cut where its voice changes, so a short reply still gets a Saved line of its own.

## Considered options

- **Linking by timing**, today's approach until now: two Phones' speakers were one voice when they talked at the same moments. Replaced: it could only join a person heard by two Phones at once, so a person heard by one Phone at a time, as when they move or speak quietly, split into several voices. On the Test clips a table of 6 to 8 people became 12 to 19 voices (#107).
- **Keeping each Phone's Diarizer speaker as one voice for the session, matched across Phones by voice.** Not taken: it trusts the Diarizer's memory of who is who, which is that Phone's alone and splits or swaps speakers over a long session, and it is the job the voiceprint now does across Phones.

## Consequences

- A turn the voiceprint is unsure of starts a voice of its own, so short turns and noisy rooms can still split a person. Saying "someone near Ana" instead, and joining unnamed voices only once their pooled speech clearly sounds alike, come with later tickets of spec #240.
- Two speakers talking at once on one Phone are no longer forced into different voices: each turn is credited by its own voiceprint, and two turns that sound alike are one voice.
- The 0.38 line is a measured starting value for a stretch compared with a 5 s voice sample; here a turn is compared with a voice's pooled turns. It is tuned on the Bench.
- Each person is transcribed once, from the Phone chosen for their Temporary voice (ADR 78). A turn on a Phone not transcribed has no words, so it is never credited; it is only compared with the voices when choosing.
