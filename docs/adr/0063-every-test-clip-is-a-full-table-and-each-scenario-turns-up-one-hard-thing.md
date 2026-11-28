# 63. Every Test clip is a full table, and each Scenario turns up one hard thing

**Status:** Today's approach, open to change by a new ADR (ADR 61). Supersedes ADR 22's line that a Test clip is heard by one or two Phones; the rest of ADR 22 stands.

Every Test clip is a full table: many people seated around one room, heard by many Phones lying anywhere on the table, with no Phone belonging to anyone and some people far from every Phone. Sessions are like that. A table holds about 8 to 12 people and 6 to 8 recording Phones, by the owner's account. One Scenario, the Typical table, is an ordinary session of that kind. Every other Scenario is the Typical table with one hard thing turned up, such as more talking over each other, more people, more distance, more noise or more echo. Everything a live session always has, such as each Phone's own drifting clock and a Phone tapping in late, happens across all the Scenarios' Test clips rather than in a Scenario of its own.

A Scenario is sized by how many independent Test clips it holds, each with its own seed, people, seating and room, rather than by its minutes of speech. The Bench judges a move by how main and the branch differ clip by clip, and the number of clips, not their length, sets how small a move it can tell apart. A Scenario that can't tell apart the moves people care about gets more clips.

We chose this because published tests of distant, many-speaker transcription do the same (`docs/research/meeting-transcription-test-methodology.md`, on the `research/meeting-transcription-test-methodology` branch). LibriCSS and MMS-MSG set an ordinary condition beside the same conversations with one factor raised. CHiME-8 weighs its situations equally. NOTSOFAR finds that the number of independent meetings sets how precise a score is. The one- and two-Phone Test clips tested picking among two Phones, which no session does, and none of those public tests has a table as big as ours, so we compose our own.

## Considered options

- **One- and two-Phone Test clips (ADR 22).** Replaced. Choosing the best of 6 to 8 Phones, with every person's words reaching several neighbours, was never tested.
- **A one-Phone Scenario.** Rejected. Sessions don't run that way, and an easy situation would be weighed the same as the hard ones.
- **Scenarios chosen one by one, each its own situation with no shared baseline.** Replaced. A change could fix the hard situations while making ordinary conversation worse, and nothing would show it.
- **Real meetings scored as recorded.** Rejected earlier (ADR 22). No public recording has a table this big, and its hard moments are rare and uneven.

## Consequences

- A Test clip is much longer and heard by more Phones than before, so making Recorded hearings costs more than one rental used to allow. The Bench's Rental limit is raised to match (ADR 45).
- People moving or turning while they talk aren't composed. A fixed simulated room can't show them well.
- Composed rooms are weakest at the fine differences between Phones that the Clock match and picking rely on. A check against real table recordings stays a later effort.
