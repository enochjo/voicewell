# 140. One tuning Bench of full-table Test clips, dealt from real turns into simulated rooms, never a gate

**Status:** Today's approach, open to change by a new ADR (ADR 101). **Absorbs ADRs 22, 63 and 64.** Read in order, ADR 63 replaced ADR 22's one- or two-Phone Test clips, and ADR 72 replaced ADR 22's rejection of keeping main's scores between runs (now ADR 142). ADR 72's addition to ADR 22, that every pull request shows a Bench run, is retired by spec #359 (ADR 142). ADR 22's "when a Test clip has no Recorded hearing that matches, the Bench refuses before anything plays" was replaced by ADR 46: stale hearings are found on the Mac and remade on a rented GPU (ADR 141).

## One Bench, never a gate

There is one Bench, a tool for tuning while working. It plays a few Scenarios, each weighed the same. Every Test clip enters through the whole live session on the audio's own clock, and the Bench shows a scoreboard per Scenario with main beside the branch, marking each move as beyond or within what the Test clips can tell apart (ADR 142). Nothing passes or fails. When a change is put through the Bench, whoever proposes it writes their judgment of the trade in the pull request, and the owner accepts or rejects it at merge. We chose this because short slices of real meetings left the hard moments rare and uneven, a worse-than-main verdict hid trade-offs that are judgment calls, and minutes of checks on every push gave little while the goal was making English sessions feel right.

The Bench tunes only from Recorded hearings. Each is made once by the GPU listener on a RunPod GPU (ADR 130) and brought home, and every side is played from it, so a move on the scoreboard comes from the change and not from the models hearing differently. Replaying is possible because the models hear every Phone on a fixed grid (ADR 120). When a Recorded hearing goes stale is ADR 141.

Separately, a live replay would run the GPU listener at talking speed on a GPU and show where each Saved line's time goes on its way to readers, and the Phone ladder would be the same live replay at one Phone count after another, up to the most a session should take. Every Phone would hear the same speech in one room, each at its own level and noise and on its own made-up clock, and the ladder would show how far behind each count falls and whether the Clock match placed every Phone. Phones each playing different audio were rejected: with no shared sound the Clock match places none but the first, so the rest are never heard (ADR 120). Neither scores, and the ladder's counts are not Test clips. The first version of the clean-sheet build has only the scoreboard played from Recorded hearings; the live replay and the Phone ladder return when a question needs them (ADR 102). Both ways of playing are kept in the design because quality needs replayable hearing and delay needs the real models at real speed; they share everything but the Listener's port.

## The Test clip set

The Test clips are composed once into a Test clip set, stored outside GitHub under a fingerprint the code records, and every machine plays the identical set. Every Phone but the first, the reference, is given a made-up offset and drift in its recipe, so the Clock match finds each Phone's place on the Bench as it must on live Phones, where timing checks are off and audio drifts (ADR 120). A Test clip is defined by its recipe and seed alone, so editing the code that composes Test clips changes nothing until someone chooses to remake the set on a branch, accepted or rejected at merge like any other change. Main is played on the set the branch names. If the recipes no longer match the stored set, the Bench stops rather than score a set the Scenarios no longer describe. We chose this because composing on every run made a Test clip's identity include the composing code, so a harmless edit made new room sound and left the Recorded hearings unusable, and main and the branch could play different audio under the same Test clip name.

## Every Test clip is a full table, and each Scenario turns up one hard thing

Every Test clip is a full table: many people seated around one room, heard by many Phones lying anywhere on the table, with no Phone belonging to anyone and some people far from every Phone. Sessions are like that. A table holds about 8 to 12 people and 6 to 8 recording Phones, by the owner's account. One Scenario, the Typical table, is an ordinary session of that kind. Every other Scenario is the Typical table with one hard thing turned up, such as more talking over each other, more people, more distance, more noise or more echo. Everything a live session always has, such as each Phone's own drifting clock and a Phone tapping in late, happens across all the Scenarios' Test clips rather than in a Scenario of its own.

A Scenario is sized by how many independent Test clips it holds, each with its own seed, people, seating and room, rather than by its minutes of speech. The Bench judges a move by how main and the branch differ clip by clip, and the number of clips, not their length, sets how small a move it can tell apart. A Scenario that can't tell apart the moves people care about gets more clips.

We chose this because published tests of distant, many-speaker transcription do the same (`docs/research/meeting-transcription-test-methodology.md`). LibriCSS and MMS-MSG set an ordinary condition beside the same conversations with one factor raised. CHiME-8 weighs its situations equally. NOTSOFAR finds that the number of independent meetings sets how precise a score is. None of those public tests has a table as big as ours, so we compose our own.

## A Test clip deals real turns from many Source meetings into a simulated room

A Test clip's conversation is built by dealing out real turns. Each person's headset speech is cut at the turn boundaries in the Source meeting's human transcript. Then 8 to 12 people from different Source meetings take turns in one new conversation. The pauses and overlaps between turns are drawn from the Source meetings' own and pushed toward the Scenario's level of talking over each other. Backchannels such as "yeah" land inside someone else's turn, and a clip holds only whole turns. Some people get a bigger share of the talking than others, as at a real table. The Answer key is the Source meetings' human words and timings, moved into clip time, so only the table and the room are made up.

The room is simulated by the image method. Each clip draws its room size and wall hardness from its Scenario's range, seats its people around a table, and lays its Phones at random spots on the table. Every other sound is also a source at a spot in that room, so each Phone hears it at its own level, as in a real room: a faint hum, café chatter played as other tables, a door or cutlery. Each Phone adds its own small hiss, at its own sensitivity. Chatter from other tables is left out of the Answer key, so words written from it count as wrong.

There are enough Source meetings that each clip is close to a fresh table. AMI meetings come in sets of four with the same four people, so the Bench draws one or two meetings from each of many sets. That gives about 130 people and about three times the speech the Test clip set uses, with women and men about evenly split (an unmeasured starting value). The first ten meetings held only 28 people, so every voice would have sat at about a third of all tables: clips would no longer be independent, and the app could be tuned to those voices.

We chose dealt turns in a simulated room because each Scenario must set its own level of overlap, distance, noise and echo while holding everything else at the Typical table, and only dealt turns in a simulated room can be set that way. MMS-MSG and LibriCSS build their test conversations the same way, and SMS-WSJ builds its rooms by the image method.

## Considered options

- **Three Benches, one at each of the app's outer edges, judged worse than main at 95% before every push.** Rejected: slices of real meetings can't be arranged into a chosen situation, a verdict turned trade-offs into failures, and Korean and translation quality took time without helping English sessions.
- **A second way in for one-Phone Test clips, straight to the speech model.** Rejected: it scores something readers never see.
- **One combined score across Scenarios.** Rejected: a common easy situation would drown out a rare hard one.
- **Running the models on every play, or listening for the Bench on the Mac.** Rejected: comparing with main and trying settings would cost minutes each time for hearing that hasn't changed, and the Mac can't run the GPU listener the app uses (ADR 130).
- **One- and two-Phone Test clips (old ADR 22's first form).** Replaced by old ADR 63: choosing among 6 to 8 Phones, with every person's words reaching several neighbours, was never tested.
- **A one-Phone Scenario.** Rejected: sessions don't run that way, and an easy situation would be weighed the same as the hard ones.
- **Scenarios chosen one by one, each its own situation with nothing shared beneath them.** (now: every Scenario is the Typical table with one hard thing turned up) Replaced: a change could fix the hard situations while making ordinary conversation worse, and nothing would show it.
- **Real meetings scored as recorded.** Rejected: no public recording has a table this big, and its hard moments are rare and uneven.
- **Composing Test clips again on every run, or from an outside recorded-speech service.** Replaced by the fixed set: the service often refused files, main and the branch would each compose with their own code, a fresh machine would need the Source meetings to play at all, and nothing would say which set a score came from.
- **Keeping the set only on the machine that made it.** Rejected: a fresh machine or a RunPod GPU would compose again from the Source meetings and could only hope to match.
- **Stacking two or three real four-person conversations.** Rejected: the turn-taking within each group is real, but the table holds several conversations at once, and a Scenario can't set its overlap.
- **Mixing measured recordings of real rooms in with simulated ones.** Rejected for now: measured rooms exist only for a few fixed speaker and mic spots, never for 12 people and 8 Phones in one room. They belong with the later realism check.
- **The same noise added to every Phone.** Rejected: every Phone would hear the room alike, which no real room does.
- **Only the ten Source meetings first downloaded.** Rejected, for the reasons above.

## Consequences

- At live settings the Clock match places the second Phone of most Test clips from their shared speech, within its usual scatter of the made-up offset. In the few too short for it to settle, a Phone is never placed and so never heard, as a live Phone that never matches (`docs/research/clock-match-on-test-clips.md`).
- The Bench is never run on push or in CI. What checks that the real RunPod connection and the real models still work end to end is the paid Install-trial workflow, started by hand (the Tests & checks ADRs, 150–159).
- A Recorded hearing is reused only for the same Test clip audio and what else ADR 141 lists. Matching is by the audio itself, so a remade set reuses whatever it shares with the old one.
- A Test clip's room sound is drawn only from its recipe and seed, and the Source meetings are needed only while the set is made, so a GPU never needs them and an outside service being down can't break a Bench run.
- A Test clip is long and heard by many Phones, so making Recorded hearings costs more than one small rental; the Bench's Rental limit is set to match (ADR 132).
- People moving or turning while they talk aren't composed: a fixed simulated room can't show them well.
- Simulated rooms are weakest at the fine differences between Phones that the Clock match and choosing a Phone rely on. A check against real table recordings stays a later effort.
- A clip's topic jumps from person to person. Nothing in the app judges whether a conversation makes sense, so the scores don't suffer, but a person listening to a clip will notice.
- AMI headsets faintly pick up the other people in their meeting. Each turn is cut tightly around its speaker, and the faint leftover stays in, far below the speaker and quieter still after the room.
