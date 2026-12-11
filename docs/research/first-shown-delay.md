# Where First shown's 1.5 s goes, and what hearing every 1 s or 0.5 s would buy

**Conclusion: the owner's guess is right, with one addition. Waiting for the next beat is the biggest part: about 1.0 s of the Bench's 1.5 s typical First shown, and 1.8 s of the slowest word in ten's 2.4 s. The other 0.5 s comes from words said in the last second before a beat: the speech model often hasn't heard them right yet with so little sound after them, so about one word in six waits a whole extra beat, 2 s. Both parts shrink with the beat, so a faster beat is the right lever. But the Bench leaves out the GPU's own work, and on the cheapest Card a live room of 10 Phones adds about another second, so live First shown today is likely about 2.5 s typical, not 1.5 s. Hearing every 1 s would make it about 1.6 s live; every 0.5 s about 1.1 s, still just over ADR 100's 1 s, for about $0.20 an hour, a fifth of the $1 limit. Every 0.5 s is close to the most the cheapest Card can keep up with. Final, now about 2 s on the Bench, barely moves with the beat: it is set by the 4 s window. The Diarizer's lag of about 0.7 s doesn't shrink with a faster beat either, but it costs only a little.**

Issue #516, for map #514. Nothing was rented: the figures are from three Quick looks of the Bench on the Mac (ADR 144), each with temporary logging that was then removed, plus the Phone ladder and full-table rentals already written up (`phone-ladder.md`, `a-full-table-on-the-smallest-card.md`).

## How a word reaches a Phone today

In plain terms (ADR 120, ADR 167, `src/voicewell/hearing/timeline/__init__.py`):

- **The beat.** Every 2 s the session sends every Phone's latest sound to the GPU in one Shared trip. The speech model hears a **window** of the last 4 s, so each moment is heard twice (Times heard 2).
- **Final words come from the middle of the window.** A word becomes final at the beat whose window holds its start in its middle 2 s, from 3 s to 1 s before the beat. A word whose window had at least a second of sound after it is heard best (ADR 167: "A word near a window's edge is heard worst").
- **Words in the window's last second are shown early, not final.** Words starting in the last 1 s before the beat are shown on the Live line as words that may still change, then made final at the next beat (`Transcript._hear_live_lines`).
- **Who said it.** Each word is credited through the Diarizer's turns on its Phone. The Diarizer works in steps of 0.72 s and hears each step about a third of a second after it ends (`REAL_STREAMING` in `hearing/listener/fake.py`), so at a beat its turns stop some way short of the beat. A word past the last turn borrows the nearest turn.
- **What the Bench measures.** First shown is timed from the end of the word in the Answer key to the first moment any Phone shows the right word (ADR 143). The Bench replays Recorded hearings on a stepped clock where the GPU takes no time, so **the GPU's work is left out** (ADR 143: "It leaves out the GPU's own working time").

## What was measured

Three Quick looks of today's main (`1038c28`), 12 Test clips, 2,379 words the headline counts as right. Their scores matched the 4 December Quick look exactly (Typical table First shown 1.50 / 2.38 s, Final 1.97 / 2.84 s). Temporary logging wrote, for every right word, when it was said and when it was first shown and first shown final; for every word heard in a window's last second, whether a Diarizer turn covered it; for every word the speech model heard, its spelling at each beat; and each Recorded hearing's GPU seconds, listening (the Diarizer and the voiceprint model) and transcribing (the speech model) apart.

## Where the 1.5 s goes

| | Typical (median) | Slowest one in ten |
|---|---|---|
| Bench's First shown today | **1.47 s** | **2.43 s** |
| If every word showed at the first beat after it was said | 0.99 s | 1.81 s |
| So: **waiting for the next beat** | about 1.0 s | about 1.8 s |
| So: **words missed at their first beat, shown a beat later** | about 0.5 s | about 0.6 s |
| Left out by the Bench: **the GPU's trip**, 10 Phones, RTX 2000 Ada | about 0.9–1.0 s | about 1 s |
| Left out by the Bench: Phone sending and the network | about 0.1 s | about 0.1 s |
| **Likely live, 10 Phones, RTX 2000 Ada** | **about 2.5 s** | **about 3.5 s** |

Every right word was first shown at a beat (2,365 of 2,379 exactly on one), never between: the beat is the clock words move on.

**Words missed at their first beat.** 79% of right words were shown at the first beat after they were said, 17% one beat later and 4% a beat early (mostly at a Phone's first beats). The ones a beat late are almost all words said in the last second before a beat:

| Sound after the word before the next beat | Words | Shown at that beat |
|---|---|---|
| 0–0.25 s | 298 | 46% |
| 0.25–0.5 s | 301 | 65% |
| 0.5–0.75 s | 305 | 69% |
| 0.75–1 s | 294 | 89% |
| 1 s or more | 1,181 | 97–100% |

**Why they are missed: mostly the speech model, a little the crediting.** Of the words the speech model later made final (3,661 heard on the Phone transcribed at both beats), the share it had already spelled the same way one beat earlier, near that window's end:

| Sound after the word in the earlier window | Spelled as its final text |
|---|---|
| 0–0.25 s | 61% |
| 0.25–0.5 s | 76% |
| 0.5–0.75 s | 81% |
| 0.75–1 s | 78% |

So with under a quarter second of sound after it, the speech model has about two words in five wrong or cut, and about one in five even with up to a second (**[inferred]** from the spellings alone; a final spelling may itself be wrong). Showing the word fails 11–15 points more often than hearing it right (46% shown against 61% heard right at 0–0.25 s, 65% against 76%, 69% against 81%). That remainder is the Transcript crediting the word, where the Diarizer's lag comes in (below).

**The GPU's trip.** In a live session the words of a beat reach the Phones only once its Shared trip is done. The Recorded hearings say how busy a room of 10 Phones keeps the GPU: on the RTX 2000 Ada a live session rents, the Diarizer and voiceprint model take 0.037–0.041 GPU seconds per Phone second and the speech model 0.081–0.100 per second of the session (it hears only the Phones chosen, ADR 120), so a room of 10 keeps the GPU 45–51% busy, and each 2 s beat's trip takes about 0.9–1.0 s. That matches the full-table rental's median 0.94 s for a trip of 8 Phones (`a-full-table-on-the-smallest-card.md`) and the Phone ladder's 0.80 s from speech to words at 10 Phones on the same Card (`phone-ladder.md`). On the A40 the room is 23–30% busy, a trip about 0.5–0.6 s. **[inferred]** The live total above adds this to the Bench's figure; no live session with this build has timed it.

## The Diarizer's lag

At each beat the Diarizer's last turn on a Phone ended a median 0.70 s before the beat (0.40 s to 1.03 s, one beat in ten either side). Of words heard in a window's last quarter second, a turn covered only 7%; of those in the quarter second before, about a third. The rest are credited to the nearest turn, which at a change of speaker is the one before, so their Live line can be the wrong person's or the word kept from another Phone.

- The lag is set by the Diarizer's 0.72 s steps and its look a third of a second ahead, not by the beat, so **a faster beat doesn't shorten it**.
- It costs little today: at most the 11–15 points between hearing a word right and showing it, and only for words in the last second before a beat, about 5% of right words a beat late. **[inferred]** Its share grows as the beat shortens, since with a 0.5 s beat every word shown early is shown inside the lag.
- It doesn't hold up showing words: a word past the last turn borrows the nearest one and shows at once, at the cost of sometimes showing it on the wrong line.

## What a faster beat would buy

Keeping the 4 s window, hearing every 1 s is Times heard 4 and every 0.5 s Times heard 8. The table assumes:

- **First shown on the Bench**: the chance of showing a word at a beat, by the sound after it, stays as measured above; a word missed at one beat is tried at the next. Simulated, then raised by the 0.13–0.18 s the simulation falls short of today's measured figure. **[inferred]**
- **Final on the Bench**: a word becomes final at the beat whose middle stretch holds its start, which with a 4 s window is about 2 s after its start whatever the beat; only the spread narrows. **[inferred]**
- **GPU work**: the speech model's grows with Times heard; the Diarizer's and voiceprint model's follow the sound, not the beat (they step through it in 0.72 s steps, ADR 120). The per-trip cost of more trips is left out, so busy shares at 0.5 s are a little low. **[inferred]**
- **Live** adds the trip (busy share × beat) and 0.1 s for sending.

| Beat, window | Bench First shown | Live First shown, RTX 2000 Ada | Live First shown, A40 | Bench Final | GPU busy, room of 10: 2000 Ada / A40 | Cost an hour, room of 10: 2000 Ada / A40 | Keeps up on the 2000 Ada? |
|---|---|---|---|---|---|---|---|
| 2 s, 4 s heard twice (today) | 1.47 / 2.43 s | about 2.5 / 3.5 s | about 2.1 / 3.1 s | 1.99 / 2.82 s | 45–51% / 23–30% | $0.11–0.13 / $0.14–0.18 | yes |
| 1 s, 4 s heard 4 times | about 0.95 / 1.7 s | about 1.6 / 2.4 s | about 1.4 / 2.1 s | about 2.0 / 2.4 s | 53–61% / 26–35% | $0.13–0.15 / $0.16–0.21 | yes |
| 0.5 s, 4 s heard 8 times | about 0.6 / 1.2 s | about 1.1 / 1.7 s | about 0.9 / 1.5 s | about 2.0 / 2.2 s | 69–81% / 33–44% | $0.17–0.20 / $0.20–0.26 | only just |

Each pair is typical / slowest one in ten. Live Final adds the trip too: today on the 2000 Ada about 3 s typical and nearly 4 s for the slowest one in ten, at or past ADR 100's 3 s.

- **Cost is not the limit.** Every row is under a third of ADR 100's $1 an hour.
- **Keeping up is.** The Phone ladder fell behind where the trips kept the 2000 Ada's GPU 93–97% busy (`phone-ladder.md`). At 0.5 s a room of 10 would keep it 69–81% busy before the extra trips' own cost, close to that edge, and a talkative room transcribes more Phones. An A40, an RTX 4000 Ada or better would have room. **[inferred]**
- **Even 0.5 s stays just over 1 s live**, since the trip and the words missed near a window's end remain. Reaching 1 s on the cheapest Card would also need fewer words missed at their first beat, or a lighter trip.
- **Shortening the window instead**, a 2 s window heard twice every 1 s, would cost no more GPU than today and bring Final to about 1 s, but every word would be heard with at most 0.5 s either side, where the speech model is weakest. The 4 s window was kept because longer windows gained only about 1% of words (`windows-and-speech-models.md`); nothing shorter than 4 s has been scored. **[inferred]**

## What a faster beat might cost in words

Unmeasured, to be scored with a remake of the Recorded hearings at each beat (map #514's "Bench rentals to measure the candidates"):

- **Words.** Each final word still comes from one Grid run, the one hearing its start in the middle stretch, with at least 1.5 s of sound after it at every beat here, so words wrong should move little. **[inferred]**
- **Erasure.** Words shown early are shown 2 to 4 times before they become final instead of once, each time with as little as a quarter second of sound after them, where about two in five are spelled differently. Erasure is 0.08–0.15 today against ADR 100's 0.2, so it may break first. **[inferred]**
- **The Diarizer's steps are longer than a 0.5 s beat**, so some beats would carry no new step for a Phone, and the Live line's credit would lean on borrowed turns more. **[inferred]**

## Sources

- Code: `src/voicewell/hearing/timeline/__init__.py` (`WINDOW_SECONDS`, `TIMES_HEARD`, `Beat.middle_from`, `Beat.middle_to`), `src/voicewell/transcript/__init__.py` (`_hear_live_lines`, `turns_nearest`), `src/voicewell/hearing/listener/fake.py` (`REAL_STREAMING`), `src/voicewell/bench/replaying/replay.py` (`_dollars_an_hour_for_a_room`), `src/voicewell/bench/replaying/scoring/__init__.py` (`_first_showings`).
- ADR 100 (First shown 1 s, Final 3 s, Erasure under 0.2, $1 an hour for 10 Phones), ADR 120 (one Shared trip a beat, 4 s heard twice), ADR 167 (middle stretch, Live lines, Diarizer lag), ADR 143 (the Bench leaves out the GPU's working time).
- `docs/research/phone-ladder.md`, `a-full-table-on-the-smallest-card.md`, `windows-and-speech-models.md`, `shared-trips.md`.
- Three Quick looks on the Mac, 5 December 2026, from Recorded hearings made on an RTX 2000 Ada (3 clips), an RTX PRO 4000 Blackwell (1) and an A40 (8).
