# 22. One tuning Bench of composed Scenarios, scored for judgment, never a gate

**Status:** Today's approach, open to change by a new ADR (ADR 61). ADR 63 supersedes its line that a Test clip is heard by one or two Phones. ADR 72 supersedes its rejection of keeping main's scores between runs, and adds that every pull request shows a Bench run; still nothing passes or fails.

There is one Bench, a tool for tuning while working. It plays a few Scenarios, each weighed the same. Each Scenario holds Test clips composed from the Source meetings' real English speech. A Test clip is lines placed on purpose in a simulated room, heard by one or two Phones, with other sounds mixed in. Every Test clip enters through the whole live session on the audio's own clock, and the Bench shows a scoreboard per Scenario with main beside the branch, marking each move as beyond or within what the Test clips can tell apart. Nothing passes or fails. Whoever proposes a change writes their judgment of the trade in the pull request, and the owner accepts or rejects it at merge. We chose this because short slices of real meetings left the hard moments rare and uneven, a worse-than-main verdict hid trade-offs that are judgment calls, and minutes of checks on every push gave little while the goal is making English sessions feel right.

The Test clips are composed once into a Test clip set, stored outside GitHub under a fingerprint the code records, and every machine plays the identical set. Every Phone but the first, the reference, is given a made-up offset and drift in its recipe, so the Clock match finds each Phone's place on the Bench as it must on live Phones, where timing checks are off and audio drifts (ADR 32). A Test clip is defined by its recipe and seed alone, so editing the code that composes Test clips changes nothing until someone chooses to remake the set on a branch, accepted or rejected at merge like any other change. Main is played on the set the branch names. If the recipes no longer match the stored set, the Bench stops rather than score a set the Scenarios no longer describe. We chose this because composing on every run made a Test clip's identity include the composing code, so a harmless edit made new room sound and left the Recorded hearings unusable, and main and the branch could play different audio under the same Test clip name.

## Two ways of playing

The first version of the clean-sheet build has only the scoreboard played from Recorded hearings. The live replay and the Phone ladder described below return when a question needs them (ADR 51).

The Bench tunes only from Recorded hearings. Each is made once by the GPU listener on a RunPod GPU (ADR 24) and brought home, and both main and the branch are played from it every run, so a move on the scoreboard comes from the change and not from the models hearing differently. Replaying is possible because the models hear every Phone on a fixed grid (ADR 23).

Separately, a live replay runs the GPU listener at talking speed on a GPU and shows where each Saved line's time goes on its way to readers. The Phone ladder is the same live replay at one Phone count after another, up to the most a session should take. Every Phone hears the same speech in one room, each at its own level and noise and on its own made-up clock. The Phone ladder shows how far behind each count falls and whether the Clock match placed every Phone. We rejected Phones each playing different audio, the harder case for hearing alone. With no shared sound the Clock match places none but the first, so the rest are never heard (ADR 32). Neither scores, and the ladder's counts are not Test clips, so it plays more Phones than a Test clip holds.

We keep both because quality needs replayable hearing, and delay needs the real models at real speed; one way of playing can't do both. They share everything but the Listener's port (ADR 21).

## Considered options

- **Three Benches, one at each of the app's outer edges, judged worse than main at 95% before every push.** Rejected: slices of real meetings can't be arranged into a chosen situation, a verdict turned trade-offs into failures, and Korean and translation quality took time without helping English sessions.
- **A second way in for one-Phone Test clips, straight to the speech model.** Rejected: it scores something readers never see; a one-Phone Test clip is a session with one Phone.
- **One combined score across Scenarios.** Rejected: a common easy situation would drown out a rare hard one.
- **Running the models on every play.** Rejected: comparing with main and trying settings would cost minutes each time for hearing that hasn't changed.
- **Listening to several-Phone Test clips live and keeping main's scores between runs.** Replaced: several-Phone scores wobbled from run to run for reasons unrelated to the change (ADR 23).
- **Remaking Test clips on every run, or from an outside recorded-speech service.** Replaced by the fixed set: the service often refused files, main and the branch would each compose with their own code, a fresh machine would need the Source meetings to play at all, and nothing would say which set a score came from.
- **Keeping the set only on the machine that made it.** Rejected: a fresh machine or a RunPod GPU would compose again from the Source meetings and could only hope to match.
- **Listening for the Bench on the Mac.** Rejected: it spends minutes on every run for hearing that hasn't changed, and the Mac can't run the GPU listener the app uses (ADR 24).

## Consequences

- At live settings the Clock match places the second Phone of most Test clips from their shared speech, within its usual scatter of the made-up offset. In the few too short for it to settle, the second Phone is never placed and so never heard, as a live Phone that never matches (`docs/research/clock-match-on-test-clips.md`).
- The Bench is never run on push or in CI, so nothing kept checks that the real models still produce words end to end.
- A Recorded hearing is reused only for the same Test clip audio, the same listener's models, the same window and Times heard, and the same places and beats the session asks of the models (ADR 46). Matching is by the audio itself, so a remade set reuses whatever it shares with the old one. When a Test clip has none that matches, the Bench refuses before anything plays.
- A Test clip's room sound is drawn only from its recipe and seed, and the Source meetings are needed only while the set is made, so a GPU never needs them and an outside service being down can't break a Bench run.
