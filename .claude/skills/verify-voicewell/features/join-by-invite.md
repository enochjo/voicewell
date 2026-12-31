# Join by invite

A Guest opens an Invite link, without signing in. They see which Group they are joining, choose the language they read in, and join with their mic or without it.

## Sub-features

- `join.invited`: the link shows You're invited, with the Group's name.
- `join.language`: the language chosen there is the one they read in.
- `join.with-mic`: Join session turns the mic on.
- `join.without-mic`: Join without mic lets them read, and the Menu says where sound goes before it turns the mic on.

## How to get to it (user POV)

- Open an Invite link that someone sent.
- Point the camera at the QR code on someone's phone.

## Driving it with verify

Preconditions: the baseline.

`$verify drive <run> join-by-invite < .claude/skills/verify-voicewell/features/join-by-invite.steps`

- **Invited (`join.invited`).** `dan follows cho`, and `1-invited` has Choir large beneath Join, as words and not a button.
- **Language (`join.language`).** `dan taps English`, then `dan taps 한국어`. Dan then reads `[kor_Hang] YES, I THINK WE ARE ALL HERE.`
- **With a mic (`join.with-mic`).** `dan taps Join session`. The microphone on the Menu's tab is green in `4-reading-korean`. Cho's and Eli's mics are off, so the captions come through Dan's.
- **Without one (`join.without-mic`).** Eli reads the same words in English. `eli taps Mic Off` says where sound goes, and turns nothing on: `6-told-where-sound-goes` still has `Mic Off`.

## Gotchas

- Until someone's mic is on, nobody gets a Caption.
- The first Turn may lack its first words, as it began before that mic was on. Wait for the second.
- The browser speaks English, so the page first offers English.
- `follows` opens what Copy link copied. It doesn't read the QR code.
