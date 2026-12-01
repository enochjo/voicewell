# 18. Who is speaking is decided by a diarization model

**Status:** Fixed by the owner: the Diarizer is NVIDIA's Nemotron. ADR 77 replaces the rest: the Diarizer only finds turns, and who is talking is decided by each turn's voiceprint.

The Diarizer is NVIDIA's Nemotron 3 Diarization. It belongs to the GPU listener (ADR 24) as its full-size model, with no other model to fall back on. It is pinned to Hugging Face's `nvidia/Nemotron-3-Diarization` at revision `52a432672732425e4c19765b9fec9b5810e6f4ba`, run at full precision (float32) in its `low_latency` streaming mode; changing any of these remakes the Bench's Recorded hearings. It follows every Phone continuously, whatever picking is set to. It streams each Phone's audio without gaps on the Recording's own clock, as one stream per Recording carried on the Shared trips (ADR 36). So who talks when never depends on a decision made after it (ADR 23). A Saved line is cut where its speaker changes, so a short reply gets a Saved line of its own. Each of the Diarizer's speakers is linked to a Temporary voice, and two speakers talking at once on one Phone are always linked to different ones.

## Considered options

- **Telling speaker changes from the model that tells voices apart, with more small rules.** Rejected: it needs about 1.5 s of speech to be trustworthy, so a 1 to 2 s reply was never cut out, and it costs too much to run continuously.
- **Following only picked Phones.** Replaced: who spoke then depended on picking, and sessions with several Phones couldn't be replayed (ADR 23).

## Consequences

- A Saved line's speaker is whoever spoke most of it. A Live line shows no name, so a name is never shown and then taken back.
- The Diarizer says where the speaker changes but doesn't separate voices. Near one Phone, a short reply's Saved line holds whatever the speech model hears of both voices.
