# Groups

People who meet together share a Group. Someone signed in makes one, and a Guest becomes a Member while a session is live. Any Member can remove another or leave, and the Group goes with its last Member.

## Sub-features

- `groups.make`: a Group made on Start is chosen at once.
- `groups.join`: a Guest becomes a Member from the Menu, and has the Group on their Start.
- `groups.remove`: a Member removed no longer has it.
- `groups.leave`: when the last Member leaves, the Group is gone.

## How to get to it (user POV)

- Start, signed in, with no Group: a new Group. With one: its name, then the + at the start of the row beneath it.
- In a session, as a Guest: the Menu, Become a Member. It asks them to sign in if they haven't.
- Start: the Group's name. Its Members stand below, each with an X, and Leave Group under them. The last Member sees Delete Group.

## Driving it with verify

Preconditions: the baseline.

`$verify drive <run> groups < .claude/skills/verify-voicewell/features/groups.steps`

- **Make (`groups.make`).** `hal taps Create`, and Start session can be tapped.
- **Join (`groups.join`).** `ida confirms Become a Member`, and `4-on-her-start` offers a session with Chess.
- **Remove (`groups.remove`).** `hal taps Remove ida`, twice. `6-removing` still has ida, on a red button, `7-removed` has only Delete Group, and `8-gone-from-her-start` no Chess.
- **Leave (`groups.leave`).** `hal taps Delete Group`, twice. `owner runs voices` lists Chess before it and not after.

## Gotchas

- Removing, leaving and deleting each take two taps on the same name, so use `taps` twice. A tap on anything else between them puts the button back.
- Become a Member is a row and the button it opens, so `confirms` taps the second. A second `taps` would shut the row.
- `taps` finds only what is on the screen, so in the row of other Groups it can tap only those before the fade.
- A Start left open doesn't hear by itself that someone joined. It asks again when the Group's name is tapped, or on coming back from a session.
