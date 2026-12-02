# 84. The Listener's own rules run over a Models' seam, which alone is faked

**Status:** Today's approach, open to change by a new ADR (ADR 61). It keeps the Listener port of ADR 39 as it is, and adds a port inside it.

The rules that turn what the three models put out into what the Listener answers lived inside the GPU listener, which won't start without a GPU, so no test ran them. They are: cutting each Phone's audio into the Diarizer's streaming steps; placing each frame on the session's clock; finding where a turn starts and ends, and carrying a speaker's talking on from one step to the next; choosing the stretch of audio a turn's voiceprint is taken from; and turning the speech model's ranked tokens into Guesses. The Listener's fake replaced them with a simpler copy of its own (#343).

Those rules now live in one pure module, **Listening**, inside the Listener's package. Listening reaches the models through the **Models' seam**, a port whose answers are the models' raw outputs: each Diarizer frame's chance of each speaker talking, the speech model's ranked tokens at each moment, and a voiceprint for a stretch of audio. The Models' seam also says how the Diarizer steps through a Phone's audio, and how a Shared trip is timed.

- **The GPU listener is Listening over the real models.** The models are loaded once per machine, which also counts the CPU cores it offers; the separate cores helper is folded in there. The Models' seam's adapter only calls them for one session, keeping that session's Diarizer memory of each Phone's speakers and the timing of its trips, as the GPU listener did.
- **The Listener's fake is Listening over scripted models**, which read the same script the fake always read. It also offers the sound of that script at each Phone, so one script drives both what the Phones hear and what the models say, and no test builds audio by hand.
- The Models' seam has one adapter and one fake (ADR 39). No test enters there: the session tests reach Listening through the session's seam, as before.
- The Listener port, its Replay and every Recorded hearing are unchanged. The GPU listener's builds are unchanged, so no Recorded hearing goes stale by this change.

The scripted Diarizer lags as the real one does, by a setting whose default is the real lag (#354): it steps through each Phone's audio as the real Diarizer's low-latency mode does, saying who talked in 10 ms frames, 0.72 s of them a step, each step heard only once a third of a second past its last frame has arrived. So it says who talks about a second behind the sound, and never in a Phone's last second, so every session test runs with the gap ADR 78's Phone for anyone starting to talk exists for.

## Considered options

- **Keep the rules in the GPU listener and make the fake's copy match it more closely.** Rejected. Two copies of one rule drift, and the copy the tests run would still not be the one the product runs.
- **Put the seam at the Listener port and fake the GPU work only, with the scripted models answering whole turns.** Rejected. Turn edges and the voiceprint's stretch would still be decided by the fake, which is what this decision exists to stop.
- **Pass the scripted voiceprint model only the stretch's audio, so it tells voices apart by sound.** Not taken yet. A stretch passed to the voiceprint model carries the Diarizer speaker it is of, which the real model ignores and the scripted one reads, so each turn's voiceprint is its speaker's as before; realistic voiceprints come with #345.

## Consequences

- A fix to how turns are found, placed or voiceprinted reaches the product and every session test at once.
- How the GPU listener's trip time splits into preparing and reading out moves slightly: the Listener's own rules, now outside the adapter, count only in the trip's whole time and the CPU's busy share.
- Session tests now run the step-by-step turns the real Diarizer gives: a speaker who talks on gives one turn per step, each with a voiceprint, rather than one per line.
