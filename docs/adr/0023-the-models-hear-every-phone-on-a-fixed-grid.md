# 23. The models hear every Phone on a fixed grid

**Status:** Today's approach, open to change by a new ADR (ADR 61). ADR 78 changes one part: the Diarizer still hears every Phone on the grid, but the speech model hears only the Phones chosen for each beat, chosen just before it hears them, and Recorded hearings keep every Phone's Grid runs so any choice replays.

The speech model and the Diarizer hear every Phone on a Hearing grid that no later decision can move, whatever picking is set to. The grid's beats are set on the session's clock, and the Clock match (ADR 32) says where each beat falls in each Phone's audio, drift included, so every Phone is heard at the same moments. At every beat, one Grid run of the speech model hears the window of each Phone's audio ending there, and the Diarizer streams the Phone's audio without gaps. Everything decided after the models, such as which Grid run each word is taken from (ADR 13), where a Saved line is cut, which Phone a person's words are taken from (ADR 17), which overheard words are dropped, which Temporary voice said it and what readers see, is worked out from what the Grid runs and the Diarizer heard. Every Phone's Grid run and Diarizer audio at a beat go to the GPU together in one Shared trip, beat after beat (ADR 36), and Grid runs are never skipped when the listener falls behind. Live, falling behind shows up as delay, not as different hearing. The window and Times heard, which set the grid spacing, are settings (ADR 13). Changing them changes what the models hear, so they are changed only as a deliberate re-listening, never as a casual try.

We chose this so that tuning can replay. Hearing used to depend on decisions. The model's window followed the open Saved line and the point where words had firmed up, runs that fell behind were skipped, and only picked Phones were heard. So nearly every setting changed what the models heard. Above all, picking changed what the models heard, so sessions with several Phones couldn't be replayed. On a fixed grid over every Phone, the Bench can play any setting from a Recorded hearing in seconds, whatever the number of Phones, and the live app hears audio exactly as the Bench does, so the Bench scores what readers see. It also leaves one way of hearing to understand.

The beats are on the session's clock rather than each Recording's own so that every Phone's Grid runs at one beat hear the same moment. What one Phone heard can then be set beside what another heard at that beat, and every Phone's window at a beat goes to the GPU in one Shared trip (ADR 36).

A beat falls on an exact sample of each Phone's audio, because the speech model scales its input over its whole window and a one-sample shift changes what it hears. Once a beat's place is given it never moves, so a Phone isn't heard until the Clock match has matched its sound. Until then the Phone shows it is getting ready and the latest stretch of its audio is kept (ADR 32). After that it is heard from the start of what was kept.

## Considered options

- **Keeping the window that followed the open Saved line, only without runs agreeing.** Rejected: it doesn't make hearing replayable, because the loop came from where the window sat, not from how many runs agreed.
- **Keeping the window that followed the open Saved line, behind a switch.** Rejected: two ways of hearing to maintain, and the old one can't be replayed.
- **A grid on picked Phones only.** Replaced: it was there because the Mac couldn't hear every Phone, which no longer shapes the app (ADR 24), and it kept picking in charge of what was heard.
- **Each Phone on its own Recording's clock.** Replaced: each Phone's Grid runs heard different moments, so they could neither be compared beat by beat nor sent to the GPU together.
- **Hearing a Phone from its rough place by timing checks, and moving its beats once its sound is matched.** Rejected: moving a beat changes what the models heard, so the hearing would depend on when the match arrived and couldn't be replayed.

## Consequences

- The window holds the previous speaker's tail, which also shifts how the model scales the whole window, so the first words of a Saved line may be heard worse. Fixing that would be designed separately, as a replayable setting.
- Saved lines take their words from the Grid runs that heard them in the middle of their windows rather than from a second transcription of their own audio (ADR 13). The speech model is only ever asked what a Grid run heard, so nothing can ask it for a window off the grid.
- Hearing every Phone costs a full grid per Phone, though the trips to the GPU stay one per beat however many Phones join (ADR 36).
- What the models hear depends on the Clock match, so changing the Clock match means remaking the Recorded hearings.
- A Phone that joins shows it is getting ready until its sound is matched, which needs a stretch of sound both it and the reference hear; its words then come all at once as it is caught up.
- The window was once fixed at 10 s every 0.5 s by the Mac listener's speech model, which had it built in and is gone.
