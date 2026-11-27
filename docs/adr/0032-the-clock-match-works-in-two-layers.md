# 32. The Clock match works in two layers: timing checks narrow the search, the sound gives the place

**Status:** Today's approach, open to change by a new ADR (ADR 61).

A Phone's timing checks are pings to the Session app. They give a rough place on the session's clock and narrow where to search. Matching the Phone's sound against the reference Recording's with GCC-PHAT on the speech band gives the exact place, and is the only way to see a Phone's audio drifting. We chose this because on real Phones the timing checks alone placed Recordings too far off to tell two copies of the same speech apart and could not see an Android drifting, while matching the sound left only a little scatter (`docs/research/clock-match-on-real-phones.md`).

The Clock match is a part of Hearing with an interface of its own (ADR 51). The Hearing grid asks it where each beat falls in each Phone's audio (ADR 23), and picking, in the Transcript, asks which moments of different Phones line up. It gives a Phone's place to hearing only once that Phone's sound is matched, since a beat once given never moves; it only needs to be steady, not perfect.

Until a stretch of a Phone's audio is placed, the Clock match matches short windows often; once placed it drops back to long windows far apart, which is enough to follow drift. So a joining Phone is heard after a few seconds of shared speech rather than after the long matches that follow drift, and most of the Bench's short Test clips are placed at the same settings live sessions use (`docs/research/clock-match-on-test-clips.md`). Until a Phone is matched, its audio is kept for hearing, but only the latest stretch. What is let go is never heard, so a Phone that never matches doesn't hold ever more audio.

The sound only gives the difference between two Phones, so one Recording is the reference, at first the Host's Phone's. Through Missing audio in the reference, every other Phone keeps its last place and drift rather than falling back to its timing checks, and a Phone whose sound hasn't been matched again since a break keeps the last drift it was matched at. If the reference stays silent longer than a setting, a placed Phone still sending becomes the reference, keeping the place and drift it had, and every other Phone is matched against it from then on. The session's clock therefore never jumps, neither when the reference drops out nor when it is handed over.

## Starting values

The values a new Clock match starts from, each tuned later on the Bench. Most are unmeasured starting values, not findings. Which are measured and which are only first choices, with how the Phone stamps its audio, which timing checks count and how stretches restart, is in `docs/research/clock-match-in-detail.md`. That note records what the earlier build did. It is history, not a list of rules to build: a new Clock match starts as the two layers above, and gains a further rule only when the Bench or a real session shows what goes wrong without it.

- Timing checks: only round trips of 150 ms or less count, the fastest fifth of them (at least 3) are used, and a straight line is fitted once 60 s of them span.
- Sound: GCC-PHAT on 100 to 4000 Hz, searching the timing checks' doubt plus 0.25 s either side; a lag counts only with a peak 8 standard deviations clear of the rest.
- Pace: a 3 s window every 1 s until a stretch is placed, then a 10 s window every 10 s.
- Drift: fitted only over 30 s of matched span, dropping lags more than 20 ms off the line; a new stretch starts after 3 lags in a row leave it.
- Reference handed over after 10 s of silence; a Phone's latest 60 s kept while it is getting ready.

## Considered options

- **Placing by timing checks alone.** Rejected: off by too much for two copies of the same speech to be told apart, and blind to drift.
- **Trusting each Phone's own count of its audio rate.** Rejected: on iPhones it is worked out from the same clock rather than measured, and on Androids it disagreed with the sound.
- **Matching the sound with no rough place first.** Rejected: the search would cover seconds rather than a narrow window, costing more and finding more false matches in echoing rooms.
- **Falling back to each Phone's timing checks while the reference is silent.** Rejected: the beats would jump by as much as the timing checks are off and jump back when it returned.
- **Putting the new reference's own timing checks under the session's clock at a handover.** Rejected: the clock would jump by however far those checks were off. Keeping the new reference's matched place is steady.
- **Matching long windows far apart from the start.** Rejected: the several long matches needed before a first place left every joining Phone unheard that long, and never placed a Phone on the Bench's Test clips.
- **Having the Bench alone match more often than live sessions.** Rejected: the Bench's scores would no longer show how live sessions behave.
- **Keeping all of a Phone's audio until it is matched.** Rejected: a Phone that never matches would hold ever more audio, and hearing would have all of it to catch up on once it did.
- **Keeping the Host's Phone the reference whatever happens.** Rejected: a meeting would depend on one person's Phone, and a Host's Phone that left or lost its audio would leave every other Phone drifting unmatched.

## Consequences

- A fault in the reference moves every other Phone.
- After a handover the other Phones carry on from their last place and drift until they are matched against the new reference, so they can be a few milliseconds off for a while.
- A Phone can only be matched over sound the reference also hears; a Phone in another room stays getting ready, the latest of its audio kept, until the session ends. It can't become the reference, since only a placed Phone can.
- A Phone that takes long to match loses the start of what it heard to hearing.
- A Phone joining mid-sentence is placed by the travel time of the one speaker heard after it joined, up to about 16 ms off (`docs/research/clock-match-on-test-clips.md`).
- In echoing rooms a reflection can win a match's peak, so single stray lags are expected and dropped by the fit.
- With 11 or more Phones on one RTX 5080 machine, some Phones were never placed, cause unknown (`docs/research/phone-ladder.md`).
