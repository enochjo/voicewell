# What readers understood once the sound judged the words

**Conclusion: with ADRs 214 and 215, a reader of a translation got both what was said and who said it right for 63% of turns, against 61% in PR 1385, over five Rooms, and for 56% against 49% in a sixth that nobody had looked at. Replies under a second gained most. The usual wait is the same, the longest waits are longer, and Khmer is still weak.**

Measured on 28 December 2026 with the Benchmark's own play and readers. Both versions played the same recordings in real time on one RTX A5000, in turns with each other and with earlier versions over two hours, with the real models and Haiku. 1385 was at `d3f3ccb5`. Each play was read twice, and the readers were the same code for both.

## Before and after

As the Benchmark prints it, for `quick`, `overlap`, `harvest`, `wedding` and `clinic` together. Before is four plays and after is three.

Before:

| Room | Read in | Said in | Turns | Stray captions | What and by whom | Every fact | Gist | Right person | Seconds to caption |
|---|---|---|---|---|---|---|---|---|---|
| all | all translated |  | 1920 | 112 | 61% | 69% | 87% | 83% | 3.4 (most 8.3) |
| all | English | English | 336 | 11 | 75% | 86% | 94% | 84% | 3.4 (most 6.9) |
| all | English | Khmer | 312 | 24 | 49% | 58% | 76% | 76% | 3.1 (most 7.4) |
| all | English | Korean | 312 | 19 | 66% | 74% | 91% | 89% | 3.0 (most 7.2) |
| all | Khmer | English | 336 | 6 | 70% | 79% | 93% | 84% | 3.9 (most 8.3) |
| all | Khmer | Khmer | 312 | 18 | 47% | 54% | 75% | 76% | 3.4 (most 7.7) |
| all | Khmer | Korean | 312 | 22 | 55% | 61% | 89% | 90% | 3.4 (most 7.6) |
| all | Korean | English | 336 | 10 | 74% | 85% | 95% | 86% | 3.7 (most 7.2) |
| all | Korean | Khmer | 312 | 31 | 50% | 57% | 76% | 75% | 3.4 (most 7.7) |
| all | Korean | Korean | 312 | 29 | 66% | 74% | 91% | 90% | 3.2 (most 7.6) |

After:

| Room | Read in | Said in | Turns | Stray captions | What and by whom | Every fact | Gist | Right person | Seconds to caption |
|---|---|---|---|---|---|---|---|---|---|
| all | all translated |  | 1440 | 88 | 63% | 71% | 88% | 89% | 3.5 (most 8.8) |
| all | English | English | 252 | 9 | 79% | 84% | 92% | 91% | 3.6 (most 7.7) |
| all | English | Khmer | 234 | 15 | 49% | 58% | 81% | 81% | 3.0 (most 7.7) |
| all | English | Korean | 234 | 20 | 68% | 76% | 91% | 96% | 3.4 (most 7.5) |
| all | Khmer | English | 252 | 11 | 70% | 75% | 88% | 92% | 3.9 (most 8.8) |
| all | Khmer | Khmer | 234 | 14 | 41% | 48% | 84% | 79% | 2.8 (most 5.8) |
| all | Khmer | Korean | 234 | 15 | 61% | 68% | 92% | 97% | 4.3 (most 7.5) |
| all | Korean | English | 252 | 10 | 76% | 83% | 92% | 90% | 3.1 (most 7.4) |
| all | Korean | Khmer | 234 | 17 | 54% | 65% | 83% | 77% | 3.2 (most 7.0) |
| all | Korean | Korean | 234 | 18 | 66% | 74% | 91% | 97% | 3.3 (most 5.6) |

"What and by whom" of each play: before 61, 58, 60 and 63%; after 65, 63 and 62%.

## The unseen Room

`market` was written before the last fix and first played once the code was final. Four of its six voices were new too. Each version played it three times.

| | Both right | Every fact | Gist | Right person | Seconds, median | Nine in ten within |
|---|---|---|---|---|---|---|
| before | 49% | 58% | 70% | 77% | 3.8 | 4.8 |
| after | 56% | 67% | 81% | 84% | 3.8 | 6.0 |

Both right in each play: before 53, 48 and 48%; after 58, 56 and 55%.

## What got better

Five Rooms, then `market`:

| | Both right | Right person | Turns nothing was shown of |
|---|---|---|---|
| Replies under a second | 29 → 41%, 24 → 39% | 54 → 73%, 44 → 67% | 29 → 17%, 42 → 18% |
| All turns | 61 → 63%, 49 → 56% | 83 → 89%, 77 → 84% | 8 → 4%, 16 → 8% |

"Twenty?", which used to vanish into the Khmer sentence around it, now has a caption of its own.

## What got worse

- **The slowest tenth of captions**: 4.6 → 5.4 seconds, and 4.8 → 6.0 in `market`. These are the turns whose words changed after a first caption had shown. The Benchmark counts the last change, and doesn't record when the first caption came.
- **Two people with alike voices were shown as one** in every play of `clinic`. 1385 kept them apart, though it wrongly gave one of those turns to the other.
- **`wedding`** fell from 55 to 50% both right, and `quick` from 53 to 52%. `quick` also showed more captions of things nobody said.
- **Khmer speakers reading their own Khmer** got every fact in 48% of turns, against 54%.
- **Facts said in English** fell from 82 to 79%.

## Where the loss is

The same 72 turns, given true cuts and voices, and read the same way:

| | Every fact | Both right |
|---|---|---|
| 1385's six hearings and prompt | 65% | 59% |
| The new loop | 74% | 68 to 71% |
| The true words | 94 to 96% | 92 to 96% |

So the words cost most, then the cuts. Haiku translates true words nearly without fault. Changing how it was asked to translate, or how it was given the conversation, moved nothing by more than 1.5 points in 1,440 readings each.

## After the session's code was reshaped

The same day, a review moved each fact about a turn into one place, without meaning to change what is heard. The new code played all six Rooms three times, and each play was read twice, beside the three plays above.

| | Both right | Every fact | Gist | Right person | Seconds, median | Nine in ten within | Shown nothing |
|---|---|---|---|---|---|---|---|
| before the review | 62% | 70% | 87% | 88% | 3.6 | 5.4 | 5% |
| after | 61% | 71% | 88% | 86% | 3.4 | 4.9 | 6% |

Both right in each play: before 64, 62 and 61%; after 60, 60 and 62%.

"Right person" fell by two points, so it was also worked out without readers, from whose voice each turn's time was shown under. All six plays then agree in every Room: 149 captions, 98% of turns covered, 90% of turns under the right voice. The difference is in how readers took garbled short replies.

A turn no longer waits for those that ended after it, which is why the slowest captions come sooner. The three new plays ran on three kinds of GPU. The one on the RTX A5000, as before the review, had 3.3 and 4.8 seconds.

## What this can't tell

- The Rooms are scripts spoken by cloned voices. No real mixed conversation was measured, and no native speaker checked the Khmer or Korean.
- `quick`, `overlap` and `harvest` were tuned on, and mistakes in `wedding` and `clinic` were looked at once before the last changes. Only `market` is unseen, and it is one Room of 24 turns.
- A few made clips are bad for both versions: "សែសិបដុល្លារ" in `harvest` was never understood.
- A Room lasts about a minute, so a Voice's habit of language has little time to form. A real session should gain more from it, but that wasn't measured.
