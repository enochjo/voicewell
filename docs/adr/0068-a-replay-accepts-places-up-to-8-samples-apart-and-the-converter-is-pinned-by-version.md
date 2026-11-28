# 68. A replay accepts places up to 8 samples apart, and the converter is pinned by its version

**Status:** Today's approach, open to change by a new ADR (ADR 61).

This puts a number on ADR 46's "a few samples" and adds the audio converter (ADR 67) to what makes a Recorded hearing stale.

**The limit is 8 samples of the models' 16 kHz audio, 0.5 ms, per beat.** A replay compares where the Mac's Clock match places each beat in each Phone's audio with where the Recorded hearing kept it. If any beat of any Phone is more than 8 samples away, the whole Test clip is refused, and a remake hears it again whole (ADR 46). A place is a position in the audio, worked out from the audio itself, so how fast the machine runs plays no part. Machines differ only in how their processors and maths libraries round, which moves a place by a sample or two.

The limit sits well between the two things it must tell apart. Rounding moves places by 1 or 2 samples. A real change to the Clock match moves them by about its own scatter, 0.5 to 8 ms, or 8 to 130 samples (`docs/research/clock-match-on-real-phones.md`, `docs/research/clock-match-on-test-clips.md`). A shift smaller than the limit changes what the models hear about as much as hearing on another kind of Card does, far below the 2-in-100 change the Bench must show (ADR 63).

**The limit is checked against what replays see.** Every replay records, for each Test clip, the largest gap between a kept place and the Mac's. The results file reports it, and warns when any clip passes half the limit. The first full remake, made on two kinds of Card ([How are Recorded hearings made for a full-table Test clip set?](https://github.com/enochjo/voicewell/issues/49)), gives the first measure: the Mac against each Card, and the Cards against each other. If the gaps come near the limit, an agent proposes a new number in a pull request with the measurements. It goes to the owner only if the number would pass 1 ms, beyond which real changes start to replay unnoticed.

**The converter is pinned by its version.** The step that turns each Phone's audio into the models' 16 kHz changes what the models hear without moving a place or the Test clip's audio. Each Recorded hearing records the converter's version, as it records the model build, and a hearing goes stale when the version changes. A deliberate change to the converter changes its version. Converters change rarely, so this seldom costs a remake.

The Mac stays the Bench's free replayer. Replaying takes seconds and costs nothing, which is what lets agents tune from Recorded hearings (ADR 23).

We chose this because the Bench needs to be good enough to show a 2-in-100 change, not to be exact. Tolerating the rounding is cheaper and steadier than removing it.

## Considered options

- **2 samples, ADR 46's "a sample or two".** Rejected. A rounding difference can now and then spread, for instance a lag that one machine counts and another drops, moving the fitted line by several samples. The Bench would then refuse good hearings, remake them for nothing and, when the Mac refused the remade ones too, stop (ADR 46).
- **16 samples, 1 ms, or more.** Rejected for now. Safer against false refusals, but a small real change, such as one moving every beat by 0.7 ms, would replay old hearings unnoticed.
- **Checking the converted sound itself.** Rejected. The Mac and a GPU machine can round the conversion slightly differently too, so it would need a limit of its own on the sound.
- **Dropping the Mac and replaying on RunPod.** Rejected. Two RunPod machines also round a sample or two apart, since hearings are made on whichever cheap Card is free, so the limit would still be needed. Each replay would add a rental and its start-up wait.
- **Never replaying, running the models fresh on every Bench run.** Rejected. About $1–1.50 and 1 to 1½ hours a run instead of seconds and nothing, when agents run the Bench many times a change.

## Consequences

- A real change to the Clock match smaller than 0.5 ms replays old hearings. Its effect is within Card noise.
- Changing the converter without changing its version replays old hearings. As with a model build, the version is part of the change.
- The limit's number is a setting agents may move within 1 ms by pull request with measurements, without a new ADR.
