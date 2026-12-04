# 141. Recorded hearings go stale by the places and beats a session asks, within 8 samples, never by code

**Status:** Today's approach, open to change by a new ADR (ADR 101). **Absorbs ADRs 46 and 68.** ADR 68 put a number on ADR 46's "a few samples" and added the audio converter to what makes a Recorded hearing stale; nothing in the two disagrees. ADR 144 (spec #433) replaced how stale hearings are remade: a Bench run never rents, and `scripts/bench remake-hearings` remakes them on one rented GPU that deletes itself; clearing and a hearing per kind of Card are gone.

## What a Recorded hearing keeps, and when it is stale

A Recorded hearing keeps, for each Phone, the beats the session asked of the models, where the Clock match placed each beat in the Phone's audio, and the GPU's seconds of work on each beat, listening and transcribing apart (ADR 120). A replay compares what the session asks now with what was kept. It refuses when a Phone is asked another beat, a beat lands somewhere else, or a beat kept is never asked, and the refusal names the Test clip and the Phone. A Recorded hearing also goes stale when the Test clip's audio, a model build, the audio converter's version, Listening's version, the window, Times heard or the hearing's format change. Nothing about the code of the Clock match, or of the step that turns its places into beats, is recorded.

**A place may differ by up to 8 samples of the models' 16 kHz audio, 0.5 ms, per beat.** If any beat of any Phone is further away than that, the whole Test clip is refused, and a remake hears it again whole. A place is a position in the audio, worked out from the audio itself, so how fast the machine runs plays no part. Machines differ only in how their processors and maths libraries round, which moves a place by a sample or two. The limit sits well between the two things it must tell apart: rounding moves places by 1 or 2 samples, and a real change to the Clock match moves them by about its own scatter, 0.5 to 8 ms, or 8 to 130 samples (`docs/research/clock-match-on-real-phones.md`, `docs/research/clock-match-on-test-clips.md`). A shift smaller than the limit changes what the models hear about as much as hearing on another kind of Card does, far below the 2-in-100 change the Bench must show.

**The limit is checked against what replays see.** Every replay records, for each Test clip, the largest gap between a kept place and the Mac's. The results file reports it, and warns when any clip passes half the limit. The first full remake, made on two kinds of Card ([How are Recorded hearings made for a full-table Test clip set?](https://github.com/enochjo/voicewell/issues/49)), gives the first measure: the Mac against each Card, and the Cards against each other. If the gaps come near the limit, an agent proposes a new number in a pull request with the measurements. It goes to the owner only if the number would pass 1 ms, beyond which real changes start to replay unnoticed.

**The converter is pinned by its version.** The step that turns each Phone's audio into the models' 16 kHz (ADR 120) changes what the models hear without moving a place or the Test clip's audio. Each Recorded hearing records the converter's version, as it records the model build. A deliberate change to the converter changes its version. Converters change rarely, so this seldom costs a remake.

**What a hearing keeps is pinned by its format, as the converter is by its version.** A change to what a Recorded hearing keeps, such as keeping listening's and transcribing's GPU time apart, raises its format by hand in the same change. A hearing kept in another format is never read: it sits under a way of hearing of its own, so the Bench finds none for today's code and a remake makes it again (ADR 144); the old one is never read again.

**Listening is pinned by its version, as the converter is.** Listening, the Listener's own rules between the models' outputs and what it answers (ADR 121), changes what a Recorded hearing holds without moving a place, the audio or a model build. Each Recorded hearing records Listening's version, and a change to what Listening answers for the same model outputs raises it by hand in the same change. A version is raised deliberately, never worked out from the code.

## Finding and remaking stale hearings

The Mac is the Bench's free replayer: replaying takes seconds and costs nothing, which is what lets agents tune from Recorded hearings. The replay alone decides which Test clips have no Recorded hearing that replays: none is kept as today's code hears, or every one kept is refused. A Bench run that finds any stops before playing and names `scripts/bench remake-hearings`, renting nothing. That command finds them the same way among the clips a full run plays, remakes them on one rented GPU (ADR 144), and replays the remade ones on the Mac; when one still won't replay, it names the Test clip and Phone rather than ending as if the rental had worked.

We chose this because a fingerprint of the code made every edit stale, even a refactor or a Python upgrade that moves no place. Each one meant a paid rental to remake hearings that would have come out the same. Checking the places and beats themselves catches every change the models would hear and none they wouldn't. And the Bench needs to be good enough to show a 2-in-100 change, not to be exact: tolerating the rounding is cheaper and steadier than removing it.

## Considered options

- **A fingerprint of the Clock match's code and its settings.** Replaced: a change that moved nothing still remade every Recorded hearing on a rental.
- **Places compared exactly, or within 2 samples ("a sample or two").** Rejected: Recorded hearings are made on a GPU and replayed on the Mac, and a rounding difference can now and then spread, for instance a lag that one machine counts and another drops, moving the fitted line by several samples. The Bench would refuse good hearings, remake them for nothing and, when the Mac refused the remade ones too, stop.
- **16 samples, 1 ms, or more.** Rejected for now: safer against false refusals, but a small real change, such as one moving every beat by 0.7 ms, would replay old hearings unnoticed.
- **Running the Clock match again before each replay to see if anything moved.** Rejected: the replay already runs the whole session, and the session asks the places as it goes, so a second pass adds time and finds nothing more.
- **Checking the converted sound itself.** Rejected: the Mac and a GPU machine can round the conversion slightly differently too, so it would need a limit of its own on the sound.
- **Dropping the Mac and replaying on RunPod.** Rejected: two RunPod machines also round a sample or two apart, since hearings are made on whichever cheap Card is free, so the limit would still be needed, and each replay would add a rental and its start-up wait.
- **Never replaying, running the models fresh on every Bench run.** Rejected: about $1–1.50 and 1 to 1½ hours a run instead of seconds and nothing, when agents run the Bench many times a change.

## Consequences

- A real change to the Clock match smaller than 0.5 ms replays old hearings. Its effect is within Card noise.
- Changing the converter or Listening without changing its version replays old hearings. As with a model build, the version is part of the change.
- The limit's number is a setting agents may move within 1 ms by pull request with measurements, without a new ADR.
