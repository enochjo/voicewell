# Remembered people

A Group remembers the people someone named. Any Member can delete one. Someone deleting their Account is asked which one is them, and only what they tap goes with it.

## Sub-features

- `people.list`: the Account lists whom the chosen Group remembers.
- `people.delete`: deleting one takes two taps.
- `people.which-is-you`: Delete Account asks which one is you, and deletes the tapped voice with the Account.
- `people.kept`: a voice nobody tapped stays in its Group.

## How to get to it (user POV)

- Name a Voice in a session, with remembering on.
- Start, signed in: the button with the Credits, then Remembered people or Delete Account.

## Driving it with verify

Preconditions: the baseline.

`$verify drive <run> remembered-people < .claude/skills/verify-voicewell/features/remembered-people.steps`

- **Which one is you (`people.which-is-you`).** `1-which-one` asks, with Cat and Liv in white. In `2-tapped`, Liv is blue. `owner runs voices` has both before Liv deletes her Account, and only Cat after.
- **Kept (`people.kept`).** The same list still has Cat, whom Liv didn't tap.
- **List (`people.list`).** `3-one-kept` has Cat alone, with an X.
- **Delete (`people.delete`).** `max taps Delete Cat`, twice. `4-deleting` has "Delete Cat" on a red button. In `5-nobody-left` the row is gone, and `owner runs voices` lists nobody for Tennis.

## Gotchas

- The row is there only while the Group in the heading remembers someone. The question asks about all their Groups, but not about a voice another Member has tapped as theirs.
- A tap under Which one is you? is kept at once, even if they don't delete the Account. A second tap takes it back.
- The row and the button are both named Delete Account, so `confirms` taps the button.
- Leave another Member in the Group: a Group whose last Member goes takes all its voices with it, so nothing would show which were tapped.
