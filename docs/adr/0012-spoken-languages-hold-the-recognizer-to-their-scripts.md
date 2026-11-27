# 12. The Spoken languages hold transcription to their scripts and tell cleanup what to expect

**Status:** Fixed by the owner: the Spoken languages limit what is transcribed. The rest is today's approach, open to change by a new ADR (ADR 61).

The speech model takes no language and picks from one vocabulary shared by about 1,600 languages, so it writes scripts nobody in the room speaks. The Host's Phone chooses one to three Spoken languages when it starts a session, pre-filled from the Group. It may change them during the session, and each change applies from then on. Transcription is held to the scripts the Spoken languages use. Cleanup is told the Spoken languages, and readers read and translate only into them.

## Considered options

- **Detecting the languages from the audio.** Rejected: it needs speech before it can decide, and the person starting the session already knows.

## Consequences

- A forgotten Spoken language is lost, not misspelt. Its speech comes out as almost nothing.
- A session can't start without Spoken languages.
- Transcription picks, at each moment, the likeliest of the speech model's top 16 guesses written in an allowed script, so the Bench can keep those guesses and apply the Spoken languages on replay. A moment whose 16 likeliest guesses are all in other scripts is heard as silence; on the Bench's audio this never changed a word.
