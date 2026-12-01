# 17. Each person's words are picked, after listening, from the Phone that hears them best

**Status:** Replaced by ADR 78: every Phone is listened to, and each person is transcribed once, from the Phone chosen before the speech model hears it. Picking and Overheard handling are deleted.

Every Phone is heard on the Hearing grid and followed by the Diarizer (ADRs 18 and 23). After listening, each person's words are taken from the Phone that hears them best, judged by how far their speech rises above that Phone's Background noise level rather than by raw loudness. Picking uses one Phone while one person talks, and a second Phone as soon as someone talks over them. Overheard words are handled the same way: they are dropped after listening rather than silenced in the audio before the speech model, and the Bench judges it as a trade. There is no mute for a person to tap.

We chose this for quality only. A near and a far Phone write the same speech differently, sometimes in different scripts, and merging their versions failed. Picking is decided after listening so that it never changes what was heard, and that lets every picking setting be replayed (ADR 23).

## Considered options

- **Picking before listening, so only picked Phones are heard.** Replaced: it was there to save the Mac's compute, which the app no longer needs now that it runs on a GPU (ADR 24), and it made sessions with several Phones impossible to replay (ADR 23).
- **Silencing an overheard voice in the audio before the speech model.** Replaced by dropping its words after listening, for the same reason.
- **Merging the same speech's text from every Phone.** Rejected: a near and a far Phone wrote the same speech differently, sometimes in different scripts, so most of their versions could not be matched to each other.
- **One Phone for everyone at each moment.** Rejected: it drops the second speaker exactly when two people talk at once.
- **Mixing or delay-and-sum before transcription.** Rejected: it needs the Phones synced to about one sample, which drifting Phones don't give.

## Consequences

- Two people sharing one Phone who talk at once still end up in one Saved line.
- Live lines follow picking's decisions just as Saved lines do. A Live line comes only from the Phone picking chose. It shows only the words heard while that Phone was picked, and it goes when that pick is withdrawn. So one speaker heard by two Phones, or handed from one Phone to another, shows once.
- A second person picked while someone else is still talking gets their Live line only once picking is sure they are someone new, so it shows a moment later. Showing it at once and taking it back was rejected. Until picking found the line overheard, the first speaker's words sat on screen twice, which is the doubling owners saw.
