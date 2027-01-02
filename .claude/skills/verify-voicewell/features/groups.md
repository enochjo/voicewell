# Groups

People who meet together share a Group. Someone signed in makes one, and a Guest becomes a Member while a session is live. Any Member can remove another or leave, and the Group goes with its last Member.

## Sub-features

- `groups.make`: a Group made on Start is chosen at once, and Cancel makes none.
- `groups.choose`: another of their Groups, tapped on Start, is the one the next session is with.
- `groups.join`: a Guest becomes a Member from the Menu, and has the Group on their Start.
- `groups.remove`: a Member removed no longer has it.
- `groups.leave`: whoever leaves no longer has the Group, and the others keep it. When the last Member leaves, the Group is gone.

## How to get to it (user POV)

- Start, signed in, with no Group: a new Group. With one: its name, then the + beneath it, named `Create Group`. Their other Groups follow it in that row, each a tap to choose, and only then does "Switch to" stand above. While a Group is named, all of Start below the top is its name, Cancel and Create.
- In a session, as a Guest: the Menu, Become a Member. It asks them to sign in if they haven't.
- Start: the Group's name. The other Members stand below, each with an X, and Leave Group under them. The last Member sees Delete Group.

## Driving it with verify

Preconditions: the baseline.

`$verify drive <run> groups < .claude/skills/verify-voicewell/features/groups.steps`

- **Make (`groups.make`).** `hal taps Create`, and Start session can be tapped. After `hal taps Cancel`, Chess is still in the heading to tap, and there is no Bridge.
- **Choose (`groups.choose`).** `1-one-group` has the + alone, without "Switch to". Hal makes Darts too. `hal taps Chess` puts Chess in the heading and shuts the panel, in `2-chosen`.
- **Join (`groups.join`).** `ida confirms Become a Member`, and `5-on-her-start` offers a session with Chess.
- **Remove (`groups.remove`).** `hal taps Remove ida`, twice. `9-removing` still has ida, on a red button, `10-removed` has only Delete Group, and `11-gone-from-her-start` no Chess.
- **Leave (`groups.leave`).** `jan taps Leave Group`, twice. `7-left` has no Chess, and `8-members` still has it, with Ida alone. At the end `hal taps Delete Group`, twice, and `owner runs voices` lists Chess before it and not after.

## Gotchas

- Removing, leaving and deleting each take two taps on the same name, so use `taps` twice. A tap on anything else between them puts the button back.
- Become a Member is a row and the button it opens, so `confirms` taps the second. A second `taps` would shut the row.
- A Start left open doesn't hear by itself that someone joined. It asks again when the Group's name is tapped, or on coming back from a session.
