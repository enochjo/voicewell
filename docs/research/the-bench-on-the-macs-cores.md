# The Bench on the Mac's cores

**Conclusion: a whole Bench run on a branch with nothing stale replays both sides' 180 Test clips in about 12 minutes on the owner's Mac (Apple M1, 8 cores, 8 GB), against about 66 played one clip at a time, with every score the same to the last digit. The 10-minute aim is not reached: memory holds it back, not the cores. Each clip played needs about 700 MB, and with the Mac's everyday programs open about 4 GB is free, so the 8 clips played at once already reach into swap.**

Issue #105, 29 November 2026, measured on this branch's code.

## What changed

- **Clips play several at once.** Each side plays its clips in 4 clip players, processes of their own, each copied from one that has already loaded the code, so a side starts them in a moment.
- **Main's side and the branch's play at once.** The branch plays each clip from its own first-kept hearing while main plays; a clip whose hearing turns out to be on another Card than main's is played again once main's is done, trying main's Card first, just as when the branch played after main. When both sides play the same hearing version, as a branch that changes nothing the models hear does, none needs it.
- **Only the hearing played is fetched.** Every clip now has two Recorded hearings, one per Card the full remake ran on (`the-full-remake-on-two-cards.md`), and both were fetched and read though only the first is played.
- **Less work a clip,** none of it changing what is computed: each Phone's kept audio grows in place rather than being copied whole at every arrival; the converter's filter is made once rather than for every stretch; a guess is a named pair; and reading a hearing keeps each spelling once and lets go of each beat as it is read.

## What one clip costs

One Typical table clip played alone, on one core:

| | Before | After |
|---|---|---|
| Fetching its hearings | 2 hearings, about 1.1 s | 1, about 0.5–1.7 s, waiting on the network |
| Reading them | 4.1 s | 2.0 s |
| The session, the Clock match and converter among it | 5.6 s | about 4.5 s |
| Scoring | 0.3 s | 0.3 s |
| In all | 11.6 s | 8.3 s |

A clip player's own memory, for a Big table clip of 6 Phones and 2 minutes: about 200 MB of code shared with every other player, then 55 MB for the Phones' audio, about 225 MB to read its hearing (300 MB before), and 80 MB for the session: about 700 MB at its height.

## Both sides at once

Both sides' 180 clips played at once by two processes of this code, as a run on a branch plays them once main has this change:

| Clip players a side | Both sides took | Swap grew by |
|---|---|---|
| 4, hearings read as before | 14.3 min | 1.5 GB |
| 3, hearings read as before | 13.5 min | 0.1 GB |
| 4, hearings read lighter | 12.0 min | 1.0 GB |

- **Every clip scored exactly as one at a time:** each side's results, every field of all 180 clips, match the full remake's Bench run (`the-full-remake-on-two-cards.md`), the 4 Echoey room clips that run remade checked from the same Card's hearing it played.
- **Until main has this change, a run on a branch takes longer:** main's side is played by main's own code, one clip at a time, about 33 minutes.
- **What would reach 10 minutes** is less memory a clip, chiefly the Recorded hearing read into memory, about 30 times its size kept; or a Mac with more memory. Neither is done here.
