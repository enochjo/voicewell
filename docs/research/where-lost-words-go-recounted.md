# Where lost words go, recounted on the hearings the Bench plays

**Conclusion: the old count's "nothing heard on any Phone" (A) was mostly an artifact. It decoded each clip's *first* kept Recorded hearing, which is often partial, while the Bench plays the first that *replays* (2nd or 3rd). On the Bench's hearing, almost every lost word is heard as *something* on some Phone. A falls to 0.7–4.8 in 100 and "misheard on every Phone" (B) takes it up. A + B, never right on any Phone, barely moves (Typical 25.6 → 25.2), so the conclusions of `where-lost-words-go.md` and #520 stand. "Right only on a Phone not chosen" (C) stays small at 1.0–4.0 in 100. Half or more of overlapped words are still right on no Phone (49.5–57.9).**

Ticket #530 of map #514. Measured on main at `1038c28` (after #512, #513), Quick look, 3 clips per Scenario, Mac replay only. Both rules ran on the same code, so only the hearing decoded for "any Phone" differs. Right, D, E and every extra-word bucket are identical under both. The old rule reproduces the published A, B and C exactly.

The Bench played hearing 3 for 10 clips and hearing 2 for big-table-2 and short-replies-2.

## Per 100 words said: old rule (first kept) → Bench rule (the one played)

| Scenario | Words | Right | A nothing heard | B misheard on every Phone | C only an unchosen Phone | D | E |
|---|---|---|---|---|---|---|---|
| Typical table | 1,081 | 58.5 | 7.7 → 2.0 | 17.9 → 23.2 | 1.7 → 1.9 | 4.6 | 9.7 |
| Talking over each other | 1,112 | 32.2 | 28.1 → 4.8 | 18.1 → 39.9 | 2.2 → 3.7 | 5.8 | 13.7 |
| Big table | 941 | 52.4 | 9.5 → 1.5 | 18.1 → 26.5 | 1.6 → 1.2 | 2.7 | 15.8 |
| Short replies | 1,080 | 57.7 | 7.2 → 0.7 | 17.2 → 23.2 | 1.9 → 2.4 | 3.6 | 12.3 |

Overlapped words only (the #520 table):

| Scenario | Words | Right | A | B | C | A + B |
|---|---|---|---|---|---|---|
| Typical table | 301 | 28.2 | 14.6 → 3.7 | 34.6 → 45.8 | 2.7 → 2.3 | 49.2 → 49.5 |
| Talking over each other | 674 | 18.4 | 35.5 → 5.5 | 24.0 → 52.4 | 2.4 → 4.0 | 59.5 → 57.9 |
| Big table | 262 | 22.1 | 15.3 → 1.5 | 38.2 → 53.1 | 2.7 → 1.5 | 53.5 → 54.6 |
| Short replies | 287 | 23.7 | 13.2 → 1.7 | 38.3 → 49.8 | 2.1 → 2.1 | 51.5 → 51.5 |

Words said alone: A 0.4–3.7, B 13.6–20.8, C 1.0–3.2.

## What changes

- **The two old notes' claims hold:** about 25 in 100 are never right on any Phone (Typical); C is small, so Phone choice isn't worth work; half or more of overlapped words are right on no Phone.
- **#520's "2–3 in 100" becomes 1.5–4 in 100.** Talking over each other rises to 4.0, but it is still too small to be worth transcribing extra Phones.
- **One reading changes.** `where-lost-words-go.md` says "239 of the 313 words nobody heard were overlapped: every Phone writes at most one of them". On the hearing the Bench plays, only 53 words in Talking over each other have nothing heard. Overlapped words are heard as something wrong: the other voice or a garble. That still fits #520's diagnosis (a CTC model writes one voice) and its remedy (separation), but the "nothing heard" share is no evidence of it.
- Right is 58.5 in the Typical table here against 59.4 in the old note: main moved (#512, #513) between the two measurements. That is not part of this recount.

## The script

The appendix of `where-lost-words-go.md`, changed as below and run with `RULE=first` or `RULE=bench`. Under `bench`, it decodes the hearing that the Bench's own `replay()` handed to `Replay` last, the one it played, so the rule cannot drift from the Bench's.

```python
import voicewell.bench.replaying.replay as _replay_module  # added beside the replay import

RULE = os.environ["RULE"]  # "first": first kept hearing (old); "bench": the one replay() played

# Spy: the hearing the Bench's replay() last handed to Replay is the one it played.
played_hearing = []
_Replay = _replay_module.Replay


def spying_replay(hearing):
    played_hearing.append(hearing)
    return _Replay(hearing)


_replay_module.Replay = spying_replay

# In main(), per clip: played_hearing.clear() beside spied.clear(), and in place of
# `(kept,) = hearings.kept_of(...)[:1]; all_heard = every_phone(kept.read(), decoder)`:
            if RULE == "first":
                (kept,) = hearings.kept_of(hearings.way_needed(clip, builds))[:1]
                hearing = kept.read()
            else:
                hearing = played_hearing[-1]
            all_heard = every_phone(hearing, decoder)
```
