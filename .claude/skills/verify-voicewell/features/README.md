# Voicewell's verification map

What people do with Voicewell, and how to prove that each still works. Read this first, then the file of the feature you changed. Words with capitals are `GLOSSARY.md`'s.

## Baseline preconditions

- `verify up <run>` has said that the run is worth driving.
- No session is live: `owner runs sessions` lists none.
- Nobody in the journey has been used in this run before.

## Driving conventions

- Each feature has a `.steps` file that drives it whole. Run it as it is, or copy the lines you need.
- Journeys with a session go one after another. `account.steps` has none, so it may run beside another.
- Let only one phone in a session have its mic on, and the others tap `Mic On` in the Menu once they have joined, which turns it off. With two, every Turn shows twice, which is the faked mic's fault: [issue 15](https://github.com/enochjo/voicewell/issues/15).
- Find things by the names in `.aria.txt`, never by where they are.

## Proof and skip reporting

- Name the feature's ID, such as `host.end`, and the way in that you used, with each picture.
- Say which ways in you didn't try. One proves nothing of another.
- If a step can't be reached, give the step and what it needed. Don't change the journey until it passes.

## Feature entry contract

Each file has a title, a paragraph on what a person sees, and four sections: `Sub-features`, `How to get to it (user POV)`, `Driving it with verify` and `Gotchas`. Leave out how the code does it.

## Features

- [Host a session](./host-a-session.md): start one, invite people, end it and read the Receipt.
- [Join by invite](./join-by-invite.md): open an Invite link, choose a language, and join, with the mic on or then off.
- [Read and name](./read-and-name.md): follow Captions, see the words as heard, name a Voice and have it remembered.
- [Groups](./groups.md): make one, become a Member, remove a Member and leave.
- [Account](./account.md): see, buy and refund Credits, sign out and delete the Account.
- [Remembered people](./remembered-people.md): delete someone a Group remembers, and say which one is you as you delete your Account.

## Not in the map

`scripts/picture` opens these: "Credits low", "Start failed", with no GPU free, "Group panel", "More Groups than fit", "Account", with a Receipt and bought Credits, "Credits open", "Confirming a refund", "Credits bought" and "Stripe unreached", which are what the tab opened to buy ends on, "Remembered people", "Which one is you", "Models", "Models with its Cards", "Scrolled up", which has Latest, "Start at home", "Signed out at home", "Privacy at home", and, in "A whole session as a Guest", a refused mic, a lost connection and a blocked Google. Nothing here sees Stripe's own checkout, or uses Share link, which opens the phone's own sheet. Nor does anything tap Cancel while a session starts: the faked start is over before a tap can land.
