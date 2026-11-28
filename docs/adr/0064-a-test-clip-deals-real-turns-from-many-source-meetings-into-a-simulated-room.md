# 64. A Test clip deals real turns from many Source meetings into a simulated room

**Status:** Today's approach, open to change by a new ADR (ADR 61).

A Test clip's conversation is built by dealing out real turns. Each person's headset speech is cut at the turn boundaries in the Source meeting's human transcript. Then 8 to 12 people from different Source meetings take turns in one new conversation. The pauses and overlaps between turns are drawn from the Source meetings' own and pushed toward the Scenario's level of talking over each other. Backchannels such as "yeah" land inside someone else's turn, and a clip holds only whole turns. Some people get a bigger share of the talking than others, as at a real table. The Answer key is the Source meetings' human words and timings, moved into clip time, so only the table and the room are made up.

The room is simulated by the image method. Each clip draws its room size and wall hardness from its Scenario's range, seats its people around a table, and lays its Phones at random spots on the table. Every other sound is also a source at a spot in that room, so each Phone hears it at its own level, as in a real room. That covers a faint hum, café chatter played as other tables, a door or cutlery. Each Phone adds its own small hiss, at its own sensitivity. Chatter from other tables is left out of the Answer key, so words written from it count as wrong.

There are enough Source meetings that each clip is close to a fresh table. AMI meetings come in sets of four with the same four people, so the Bench draws one or two meetings from each of many sets. That gives about 130 people and about three times the speech the Test clip set uses, with women and men about evenly split (an unmeasured starting value). The first ten meetings held only 28 people, so every voice would have sat at about a third of all tables. Clips would no longer be independent, and the app could be tuned to those voices.

We chose this because ADR 63 needs each Scenario to set its own level of overlap, distance, noise and echo while holding everything else at the Typical table. Only dealt turns in a simulated room can be set that way. MMS-MSG and LibriCSS build their test conversations the same way, and SMS-WSJ builds its rooms by the image method (`docs/research/meeting-transcription-test-methodology.md`, on the `research/meeting-transcription-test-methodology` branch).

## Considered options

- **Stacking two or three real four-person conversations.** Rejected. The turn-taking within each group is real, but the table holds several conversations at once, and a Scenario can't set its overlap.
- **Mixing measured recordings of real rooms in with simulated ones.** Rejected for now. Measured rooms exist only for a few fixed speaker and mic spots, never for 12 people and 8 Phones in one room, so they can't describe one consistent table. They belong with the later realism check (ADR 63).
- **The same noise added to every Phone.** Rejected. Every Phone would hear the room alike, which no real room does, and picking would be judged on noise it never meets.
- **Only the ten Source meetings first downloaded.** Rejected, for the reasons above.

## Consequences

- A clip's topic jumps from person to person. Nothing in the app judges whether a conversation makes sense, so the scores don't suffer, but a person listening to a clip will notice.
- AMI headsets faintly pick up the other people in their meeting. Each turn is cut tightly around its speaker, and the faint leftover stays in, far below the speaker and quieter still after the room.
- Simulated rooms are weakest at the fine differences between Phones that the Clock match and picking rely on (ADR 63).
