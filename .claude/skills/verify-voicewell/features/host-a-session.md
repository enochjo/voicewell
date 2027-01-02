# Host a session

Someone signed in starts a session with one of their Groups, brings people in with an Invite link, and ends it for everyone. They then see a Receipt of what it cost.

## Sub-features

- `host.models`: the Host chooses the Sizes of the Speech models, and sees which Cards can run the two.
- `host.start`: Start session leads to a session that the Host can join.
- `host.invite`: the Host copies an Invite link that lets a Guest in.
- `host.end`: ending it tells every phone, and leaves the room free for another session.
- `host.receipt`: the Host sees the Receipt, and the Front desk keeps the same one.

## How to get to it (user POV)

- Start, signed in, with a Group chosen: Start session.
- To choose the Sizes: Models, on Start once a Group is chosen. The list of Cards opens inside it.
- The end of a session: Done, which leads back to Start.
- To invite: Copy link, Share link or the QR code, in Voicewell's first Bubble or under Invite in the Menu.
- To end: the Menu, End session, then End for everyone.

## Driving it with verify

Preconditions: the baseline.

`$verify drive <run> host-a-session < .claude/skills/verify-voicewell/features/host-a-session.steps`

- **Models (`host.models`).** `ann taps 7B` takes the count from 15 cards to 11, and `2-models` lists those, cheapest first. The Receipt then says CTC 7B.
- **Start (`host.start`).** `ann taps Start session`, and `3-before-joining` has Starting and Cancel, or Join session if it is ready by then. `ann taps Join session` gets her in.
- **Invite (`host.invite`).** `ann taps Copy link`, then `ben follows ann`. Ann's Menu says `2 here`.
- **End (`host.end`).** `owner runs sessions` lists Book club before `ann taps End for everyone`, and nothing after. `8-guest-told` tells Ben that the session has ended. Ann then starts another, which `owner runs sessions` lists.
- **Receipt (`host.receipt`).** `7-receipt` and `owner runs receipts ann@voicewell.test` have the same card, costs, tokens and Credits. After `ann taps Done`, `Latest receipt $0.00` in the Account opens the same paper, in `9-latest-receipt`.

## Gotchas

- `owner runs sessions` lists only sessions that are starting or live. An empty list doesn't prove that the GPU is gone, which may take 30 seconds more.
- A session of a few seconds costs less than a cent, so the Receipt says $0.00 and Credits stay $5.00. That doesn't prove the sums: `scripts/test src/voicewell/test_front_desk/test_sessions.py` does.
- Start session with a Group whose session is live joins that one, as a Guest without End session.
- Copy link says Copied for two seconds only.
- Under Invite in the Menu, use `confirms Copy link`: the first Copy link is in the Bubble behind, and `taps` gets stuck on it.
- The page writes times as the browser's zone has them, and the owner's commands in UTC.
