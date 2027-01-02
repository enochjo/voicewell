# Join by invite

A Guest opens an Invite link, without signing in. They see which Group they are joining, choose the language they read in, and join, which turns their mic on. They can turn it off and go on reading.

## Sub-features

- `join.invited`: the link shows You're invited, with the Group's name.
- `join.language`: the language chosen there is the one they read in.
- `join.with-mic`: Join session turns the mic on, once the browser allows it.
- `join.mic-off`: Mic in the Menu turns the mic off, and they go on reading. Another tap turns it on, and so does Turn on mic, which stands below the Captions while it is off.

## How to get to it (user POV)

- Open an Invite link that someone sent.
- Point the camera at the QR code on someone's phone.

## Driving it with verify

Preconditions: the baseline.

`$verify drive <run> join-by-invite < .claude/skills/verify-voicewell/features/join-by-invite.steps`

- **Invited (`join.invited`).** `dan follows cho`, and `1-invited` has Choir large beneath Join, as words and not a button.
- **Language (`join.language`).** `dan taps Language English`, then `dan taps 한국어`. `2-languages` has the list under its row. Dan then reads `[kor_Hang] YES, I THINK WE ARE ALL NEAR.`
- **With a mic (`join.with-mic`).** `dan taps Join session`. The microphone on the Menu's tab is green in `4-reading-korean`. Cho's and Eli's mics are off, so the captions come through Dan's.
- **Mic off (`join.mic-off`).** Eli reads the same words in English. `eli taps Mic On` turns his off in `5-reading-with-the-mic-off`, and `eli taps Mic Off` turns it on at once in `6-mic-on-again`. Once it is off again, `eli taps Turn on mic` does the same, and that button goes.

## Gotchas

- Until someone's mic is on, nobody gets a Caption.
- The first Turn may lack its first words, as it began before that mic was on. Wait for the second.
- The browser speaks English, so the page first offers English.
- `follows` opens what Copy link copied. It doesn't read the QR code.
