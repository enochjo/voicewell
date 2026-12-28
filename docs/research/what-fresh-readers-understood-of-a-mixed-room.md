# What fresh readers understood of a mixed room

**Conclusion: in twelve mixed-language rooms, a reader who saw only a translation got both what was said and who said it right for 69% of turns, against 45% on `main`, and had the final translation a median of 3.2 seconds after the speaker stopped, against 5.8. In two rooms neither had met, it was 67% against 41%. In English meetings the two are level. The goal isn't met: too many facts go wrong, most of all in Khmer, and a reply of under a second is often lost.**

## Against main

Both played the same recordings in real time through their own real session, with their own shipped models and settings, three times each, on 28 December 2026. `main` was at `7e56830f`; this was at `fe7c0725` twice and `35f5f268` once. The same readers scored both without being told which was which. This mostly had the slower cards, so its seconds are, if anything, too high.

| Rooms | Turns | | Both right | Every fact | Right person | Seconds, median |
|---|---|---|---|---|---|---|
| All 12 mixed-language rooms | 1908 | `main` | 45% | 57% | 81% | 5.8 |
| | | this | 69% | 75% | 94% | 3.2 |
| 2 of those that neither had met | 288 | `main` | 41% | 50% | 83% | 6.3 |
| | | this | 67% | 74% | 94% | 3.7 |
| 5 English meetings, one speaker | 822 | `main` | 58% | 58% | 84% | 8.6 |
| | | this | 61% | 68% | 77% | 10.6 |
| 5 English meetings, two speakers | 1014 | `main` | 31% | 43% | 52% | 5.8 |
| | | this | 30% | 44% | 54% | 4.9 |

The meetings are `main`'s own Clips, read in Korean and Khmer. In the mixed rooms, turns said in Khmer went from 30% to 56% both right, Korean from 46% to 77% and English from 58% to 75%. Replies of under a second were lost in 56% of cases on `main` and 15% here.

`main` was better at three things:

- **Your own language was final sooner**: 2.3 seconds against 3.1 in the mixed rooms, and 3.4 against 6.4 in the meetings.
- **Nobody was invented in the meetings.** Here two of the ten showed one person too many. In the mixed rooms `main` showed too few in two rooms and one too many in a third; this showed one too many in two.
- **It never lost a session.** This did, on 3 of the 10 meetings, when a phone's mic came on just as someone began to talk. That is fixed, and those meetings have since played through three times.

The rest of this page is about this version alone, before that fix, and isn't compared with `main`.

Measured on 28 December 2026 with `scripts/bench`, at `3e7b84e8` for the two hard rooms, each played three times, and at `a042333a` for the others, each played once. Every room was played in real time, on the kinds of card sessions rent, through the real session with the real models and the real Haiku.

## How to read the tables

A fresh reader, a Haiku that sees only one language's captions, says of each line who said it and what they said. A second Haiku, given what was truly said, finds each turn in the reader's lines and grades it (ADR 210).

- **Both right**: every fact, under the right person, and nobody else's words mixed in. Captions of things nobody said count against it.
- **Every fact**: the point and every fact that matters. **Gist** is generous.
- **Right person**: every line that holds the turn is credited to who said it, and holds nobody else's words.
- **Seconds** run from the end of the speech to the last change of its caption.

Only turns read in another language than they were spoken in are counted.

## Two hard rooms

Six people each, two for each language, with voices no earlier room had. In `quick`, eight short replies come in the middle of someone else's turn, and three phones are 0.1 to 0.4 seconds late. In `overlap`, 6 of 24 turns begin 0.7 to 2 seconds before the last one ends, on four phones.

| | Turns | Both right | Every fact | Gist | Right person | Seconds, median | Seconds, most |
|---|---|---|---|---|---|---|---|
| quick | 144 | 48% | 69% | 91% | 69% | 3.4 | 9.0 |
| overlap | 144 | 65% | 72% | 97% | 97% | 3.4 | 5.5 |
| both | 288 | 57% | 71% | 94% | 83% | 3.4 | 9.0 |
| Said in English | 96 | 62% | 77% | 91% | 80% | 3.6 | 7.2 |
| Said in Korean | 96 | 61% | 74% | 98% | 84% | 3.1 | 9.0 |
| Said in Khmer | 96 | 48% | 61% | 93% | 85% | 3.6 | 8.0 |
| Turns under 1 second | 42 | 26% | 71% | 81% | 36% | 3.1 | 7.9 |
| Longer turns | 246 | 62% | 71% | 96% | 91% | 3.4 | 9.0 |

These rooms are no longer unseen: the app was tuned on them.

**One run says little.** An earlier version of this page gave 60% both right and 86% right person, from one run. Played three times each, the same rooms gave:

| Code | Card | Both right, each run | All three | Right person | Seconds, median |
|---|---|---|---|---|---|
| `bdbea9c0`, before the code was tidied | RTX 2000 Ada | 48%, 53%, 49% | 50% | 81% | 3.6 |
| `d404a41a`, after | RTX 2000 Ada | 51%, 52%, 49% | 51% | 81% | 3.6 |
| `3e7b84e8`, the last | RTX 3090 | 59%, 54%, 58% | 57% | 83% | 3.4 |

So tidying the code changed nothing a reader would notice. The last row's gain may come from its faster card, or from chance.

## Seven easier rooms, before and after

"Before" is the app at `59136f30`, scored again the new way. It ran on a faster card, so the seconds don't compare.

| Room | Turns | Both right, before | after | Every fact, before | after | Right person, before | after | Seconds, after |
|---|---|---|---|---|---|---|---|---|
| moving | 46 | 78% | 81% | 83% | 85% | 96% | 96% | 3.0 |
| shop | 44 | 66% | 66% | 66% | 68% | 100% | 95% | 3.1 |
| real3 | 44 | 68% | 52% | 73% | 57% | 100% | 100% | 3.9 |
| six | 72 | 73% | 72% | 74% | 75% | 99% | 97% | 2.4 |
| ten | 100 | 74% | 66% | 79% | 71% | 98% | 97% | 3.1 |
| lost | 44 | 56% | 70% | 77% | 80% | 70% | 91% | 3.1 |
| school | 44 | 64% | 68% | 75% | 73% | 80% | 86% | 3.0 |
| all | 394 | 69% | 68% | 76% | 73% | 93% | 95% | 3.0 |

Overall nothing changed beyond the noise. `lost` gained most, and `real3` and `ten` lost some, which could be chance: one room read twice differs by up to about 10 points.

## Examples from the two hard rooms

These are from the single run of `a042333a`.

| Said | The reader saw | |
|---|---|---|
| They told me they can't come before Monday. | 월요일 전에는 올 수 없다고 했어요. | right |
| ខ្ញុំមានសោបន្ទប់នោះ។ ខ្ញុំអាចបិទទឹកបាន។ (I have the key to that flat. I can turn off the water.) | 저한테 그 방 열쇠가 있어요. 제가 물을 잠글 수 있어요. | right |
| Ninety dollars. | 구십 달러. | right |
| ខ្ញុំមិនទាន់បានទូរស័ព្ទទៅលោកគ្រូចាន់ទេ។ (I haven't called Teacher Chan yet.) | I haven't called Teacher Chan yet. | right |

The worst:

| Said | The reader saw | What went wrong |
|---|---|---|
| Twenty? | nothing | Said between two halves of someone else's sentence, and lost in every language. |
| ហេតុអ្វី? (Why?) | nothing of its own | The speaker before and after it was shown as talking without a break. |
| អរគុណច្រើន។ ខ្ញុំមានតែត្រីនិងបន្លែបន្តិចបន្តួចទេ។ (Thank you very much. I only have some fish and a few vegetables.) | Thank you very much. I only have to say no, not a little, not at all. | Invented. |
| Take a torch, because the light in there doesn't work. | So I think her doesn't work, because the light in there doesn't work. | Someone else was talking at the same time. |
| ថ្លៃណាស់។ ឆ្នាំមុនយើងបង់តែហុកសិបដុល្លារទេ។ (That's expensive. Last year we paid only sixty dollars.) | 우리는 육십 달러만 내면 되나요? (Do we have to pay only sixty dollars?) | A complaint became a question. |
| Number five oh two. Nobody has lived there since June. | 5호나 2호에는 6월 이후로 아무도 살지 않아요. (Nobody has lived in number 5 or 2 since June.) | A wrong number. |

## What this can't tell

- **No real conversation was measured.** Real people here read sentences aloud, and the conversations are scripts spoken by voices cloned from real people. No native speaker has checked the Korean or Khmer.
- **No fourth language was tried.** Adding one is a small edit (ADR 171), but how well it would be heard is unknown.
- **Few people are new to the app.** An earlier version of this page called moving, shop and real3 "never met". Moving and shop reused the voices of two rooms used while designing, and real3 probably did too.
- **People in the seven easier rooms hardly talk over each other.** An earlier version said they do in 12 to 20% of turns. That was how often the simulator tried to. In moving, shop and real3 it is 5 of 67 turns, by a third of a second at most.
- **Khmer from cloned voices may be harder than real Khmer.** Even in silence it is misheard in 17 to 18% of characters, against 3 to 6% for Korean and under 1% for English.
- The phones' network is imitated by a fixed delay with some jitter in the hard rooms, and by none in the others.
- FLEURS doesn't say who its speakers are, so they were told apart by the same voice model the app uses, which makes "right person" easier in real3.

## What would help most

- **Short replies.** The Diarizer often marks a reply on one phone and misses it on the one being listened through.
- **Better hearing.** With perfect hearing, the same Haiku got every fact in 94% of turns in moving and shop. LLM 7B at 4 bits took 4.5 GB and 0.66 seconds a turn, but gained only 1 to 4 points over 226 turns, for 31 GB more to download at every start.
- **A faster card.** The same rooms waited about 0.3 seconds less on an RTX PRO 4000.
