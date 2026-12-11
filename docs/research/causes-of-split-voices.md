# What each cause of split voices costs

**Conclusion: if every Diarizer speaker were linked to the right person, the Transcript would lose about 71 of today's 92 extra words in 100 said, Overheard words would fall from 63 to 12 in 100, and tcpWER from 139% to 69%. No one cause holds most of that. Fixed alone, ADR 167's "two speakers of one Phone are never one voice" saves about 31, deciding a voice at the first word saves about 27, and timing that links two different people saves about 19. The causes overlap, so these do not add up. A Phone stalling while another first hears someone saves about 1, and words with no Diarizer turn save about 4, though they make about 4.5 of each clip's 8 extra voices. About 21 extra words in 100 would remain even with perfect linking, mostly words the Diarizer puts in the wrong person's turn, and in the Noisy room, other tables' chatter.**

Ticket: [How many of the extra words does each known cause of split voices make?](https://github.com/enochjo/voicewell/issues/107), on the map [the way to a spec for one person heard by several Phones being one voice](https://github.com/enochjo/voicewell/issues/106). 30 November 2026, main at `ccb0f40`.

## How it was measured

All 180 Test clips were replayed free on the Mac from main's Recorded hearings, all made on RTX 2000 Ada Cards. Every beat that Hearing handed the Transcript was kept. Feeding those beats into a fresh Transcript gives exactly the session's Transcript, checked on every clip. The Transcript was then rerun from the same beats, once for each cause, with an oracle that knows the Answer key and fixes that cause alone, perfectly. Every result was scored by the Bench's own scoring. On today's Transcript it gives the same wrong, extra and Overheard words as `score` on all 180 clips.

**Who each Diarizer speaker really is.** A Phone's Diarizer speaker is taken to be the person in the Answer key who talks most during its turns over the whole clip. This is the oracle's one judgment call, and it is rough when people talk over each other.

**Each link decision is sorted** when it is made, the moment a speaker says its first word, against the right voice: a voice already given to a speaker of the same person on another Phone, or on this one.

| Kind | What happened | How many of 8,345 speakers |
|---|---|---|
| Right | linked to the right voice, or given a new voice when no right one existed | 5,959 |
| **Too early** (cause 1) | given a new voice, though timing over the whole clip would reach `LINKED_SHARE` | 487 |
| **Same Phone** (cause 2, ADR 167) | the right voice was already held by another speaker on this Phone, so it could not be used | 625 |
| **Stalled** (cause 3) | given a new voice only because the Phone that knew the person had not been heard as far yet | 30 |
| **Wrong link** (new) | linked by timing to another person's voice, though the right voice existed | 455 |
| **False link** (new) | linked by timing to another person's voice when this person had no voice yet | 361 |
| **Timing never tells** (new) | given a new voice, and timing would not link it even over the whole clip | 292 |

**Words with no Diarizer turn** (cause 4): 3,461 words were kept with no turn, and all but 42 were said by someone in the Answer key.

**Fixing a cause perfectly** means that whenever a decision of that kind comes up, the oracle gives the right voice instead. For words with no turn, it credits them to the person who said them, through the same "hears best" check as every other word. Everything downstream, including which Phone keeps a word and which words are dropped as Overheard, then runs as the code runs today. So each figure is an upper bound: what a perfect fix for that cause alone could save.

## What each cause costs

Extra words saved by fixing each cause alone, in words per 100 said. Overheard words saved are in brackets. The Overheard figures count as the Bench counts them.

| Scenario | Today: extra (Overheard) | Too early | Same Phone (ADR 167) | Stalled | No turn | Wrong or false link | Timing never tells | Every link right | Perfect linking | Left after perfect |
|---|---|---|---|---|---|---|---|---|---|---|
| Typical table | 76 (57) | 25 (20) | 25 (20) | 2 (1) | 3 (2) | 18 (15) | −3 (−2) | 57 (45) | 61 (47) | 15 (10) |
| Talking over each other | 76 (50) | 23 (16) | 22 (15) | 0 (0) | 4 (3) | 19 (13) | 0 (0) | 55 (37) | 59 (40) | 17 (10) |
| Big table | 104 (80) | 29 (24) | 34 (27) | 0 (0) | 7 (5) | 28 (23) | 4 (3) | 70 (57) | 79 (64) | 24 (16) |
| No Phone nearby | 73 (56) | 26 (21) | 21 (17) | 5 (5) | 2 (2) | 16 (13) | −1 (−1) | 58 (47) | 61 (49) | 12 (7) |
| Noisy room | 132 (67) | 21 (11) | 50 (26) | 1 (1) | 2 (1) | 3 (2) | 11 (5) | 89 (46) | 92 (47) | 40 (20) |
| Echoey room | 96 (69) | 36 (26) | 37 (27) | 0 (0) | 4 (3) | 31 (24) | 1 (0) | 74 (55) | 79 (58) | 17 (11) |
| **All 180 clips** | **92 (63)** | **27 (20)** | **31 (22)** | **1 (1)** | **4 (3)** | **19 (15)** | **2 (1)** | **67 (47)** | **71 (50)** | **21 (12)** |

"Every link right" fixes every kind of link decision at once, and "Perfect linking" adds the words with no turn. Fixing both timing causes together, too early and stalled, saves 28. "Timing never tells" saves a little less than nothing in two Scenarios: a right link there sometimes lets another Phone's copy of a word through instead.

tcpWER, today and with perfect linking:

| Scenario | Today | Perfect linking |
|---|---|---|
| Typical table | 113% | 53% |
| Talking over each other | 138% | 79% |
| Big table | 139% | 61% |
| No Phone nearby | 110% | 49% |
| Noisy room | 203% | 112% |
| Echoey room | 133% | 55% |
| All | 139% | 69% |

- **The causes overlap.** One person heard by three Phones can be split by an early decision on one Phone and by ADR 167 on another, and fixing either alone leaves the other's copy as extra words. Fixed alone, the causes save 27, 31, 19, 1, 4 and 2, but all of them together save 71, not their sum. Linking every Phone's copy of a person to one voice is what lets "hears best" keep only one copy.
- **Fixing one cause alone saves at most about a third.** Only fixing every link removes most extra words.
- **ADR 167 matters most where the Diarizer splits people most.** In the Noisy room, the Diarizer gave one person two or more speakers on one Phone 776 times across the 30 clips, against 101–134 times in the other Scenarios. That is why ADR 167 costs 50 words there.
- **Two causes the ticket did not name are large.** Timing links two different people 816 times, and fixing those alone saves 19. Fixing them gives more voices, not fewer (16.8 a clip against 16.1), but far fewer extra words. Timing never links 292 speakers at all, mostly in the Noisy room (170); these are the cases where comparing voices by sound could help.
- **A stalled Phone hardly matters on these clips:** 30 decisions, about 1 word in 100, and 5 in No Phone nearby. The Test clips' Phones rarely fall behind.

## Extra Temporary voices

Voices per clip, against the people who speak in it.

| Scenario | People | Today | Too early | Same Phone | Stalled | No turn | Perfect linking |
|---|---|---|---|---|---|---|---|
| Typical table | 7.6 | 14.4 | 12.9 | 12.1 | 14.3 | 10.2 | 6.6 |
| Talking over each other | 8.9 | 17.4 | 15.3 | 14.9 | 17.3 | 12.6 | 7.8 |
| Big table | 10.1 | 17.9 | 16.0 | 14.9 | 17.8 | 12.4 | 8.6 |
| No Phone nearby | 7.6 | 13.8 | 12.4 | 11.4 | 13.6 | 9.6 | 6.4 |
| Noisy room | 7.5 | 18.6 | 16.6 | 14.2 | 18.5 | 15.3 | 5.6 |
| Echoey room | 7.4 | 14.5 | 12.7 | 12.1 | 14.5 | 9.7 | 6.0 |
| All | 8.2 | 16.1 | 14.3 | 13.3 | 16.0 | 11.6 | 6.8 |

- **About 8 extra voices a clip**, and the cause that makes most of them, words with no turn (4.5 a clip), makes few extra words: each Phone with such words gets one small voice of its own.
- With perfect linking there are fewer voices than people, because some people say too little for any Phone to keep a word.

## What remains with perfect linking

About 21 extra words in 100 said, of which 12 are Overheard and 8 are not said by anyone at that moment.

- **[inferred] Overheard words with perfect linking** are words a Phone heard inside one person's Diarizer turn while someone else said them, so they are credited to the wrong person. Linking cannot fix this; the Diarizer's turns, or picking by loudness word by word, could.
- **[inferred] Words no one said** are 20 in 100 in the Noisy room, against 4–8 elsewhere. That Scenario's other tables chatter, and their words are in no Answer key.

## Limits

- **Upper bounds, not forecasts.** A real fix knows less than the oracle, which knows who spoke and the whole clip. The "too early" figure assumes the link is made at the first word, as if the evidence had already arrived. Waiting for it would also delay words (ADR 167).
- **The oracle's judgment of who a speaker is** comes from talk time overlapping the Answer key. It is rough for speakers who mostly talk over others: by that measure, more than half of all speakers had under 70% of their talk time from one person. So "perfect linking" is not quite perfect, and some of what remains may be the oracle's mistakes.
- **One kind of Card.** Every clip replayed its RTX 2000 Ada hearing. `the-full-remake-on-two-cards.md` found the two Cards' scores agree to a tenth of a word in 100.
- The scripts were throwaway and have been deleted (owner, 30 Nov 2026); they lived under `scratch/split-voice-causes/` on a research branch: `capture.py.txt` keeps each clip's beats, `causes.py.txt` reruns and scores the variants, and `summary.py.txt` prints the figures above (`summary-output.txt`). They are kept as text so the repo's checks skip them. Capturing took about 35 minutes on the shared Mac, and the variants about 11.
