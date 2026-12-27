# What fresh readers understood of a mixed room

**Conclusion: in three rooms the app had never met, readers who saw only a translation were shown the right person for 99% of turns and got every fact right in 70% of them, a median of 2.9 seconds after the speaker finished. Who said it and how soon are good enough to follow and reply. What was said is not yet right often enough when Khmer is spoken: every fact in 53% of turns.**

Measured on 27 December 2026 with `scripts/bench` at `59136f30`, on an NVIDIA RTX PRO 4000 with 24 GB, of which about 12 GB was used. Each room was played once, in real time, through the real session over real connections, with the real Haiku.

## How to read the table

A fresh reader, a Haiku that sees only one language's captions, retells each line. A second Haiku, given what was truly said, grades it.

- **Every fact** is the strict measure: the point and every fact that matters.
- **Gist** is generous. It let "return the old refrigerator" pass for "hand back the old keys". I read 42 grades by eye: the "every fact" grades were fair.
- **Right person** means the turn stood under the Voice that is mostly that person.
- **Seconds** run from the end of the speech to the last change of its caption.

Only turns read in another language than they were spoken in are counted. A grade can be the reader's own mistake: one read ninety in a correct Khmer caption as fifty.

## Three rooms the app had never met

| Room | Translated turns | Right person | Gist | Every fact | Seconds, median | Seconds, most |
|---|---|---|---|---|---|---|
| moving | 46 | 96% | 98% | 80% | 2.7 | 5.3 |
| shop | 44 | 100% | 100% | 66% | 2.9 | 4.8 |
| real3 | 44 | 100% | 98% | 64% | 3.3 | 5.9 |
| all | 134 | 99% | 99% | 70% | 2.9 | 5.9 |
| Read in English | 39 | 100% | 100% | 67% | 2.7 | 4.5 |
| Read in Korean | 46 | 98% | 98% | 70% | 2.8 | 4.5 |
| Read in Khmer | 49 | 98% | 98% | 73% | 3.2 | 5.9 |
| Said in English | 56 | 96% | 100% | 77% | 3.0 | 5.9 |
| Said in Korean | 42 | 100% | 98% | 76% | 2.8 | 4.8 |
| Said in Khmer | 36 | 100% | 97% | 53% | 2.9 | 4.5 |

## Ten rooms used while designing

| Room | Translated turns | Right person | Gist | Every fact | Seconds, median | Seconds, most |
|---|---|---|---|---|---|---|
| dinner | 44 | 100% | 98% | 89% | 3.0 | 5.4 |
| clinic | 50 | 100% | 98% | 80% | 2.9 | 3.8 |
| site | 48 | 100% | 92% | 73% | 3.0 | 4.0 |
| school | 44 | 86% | 82% | 70% | 3.0 | 4.1 |
| lost | 44 | 86% | 89% | 68% | 2.8 | 6.7 |
| real1 | 40 | 100% | 98% | 80% | 3.2 | 5.4 |
| real2 | 48 | 100% | 96% | 75% | 3.4 | 5.5 |
| six | 72 | 100% | 92% | 72% | 1.9 | 4.7 |
| ten | 100 | 100% | 96% | 71% | 2.6 | 4.6 |
| eightphones | 44 | 100% | 100% | 93% | 3.1 | 4.4 |
| all | 534 | 98% | 94% | 76% | 2.8 | 6.7 |
| Read in English | 171 | 98% | 91% | 72% | 2.5 | 4.2 |
| Read in Korean | 178 | 98% | 94% | 78% | 2.8 | 4.7 |
| Read in Khmer | 185 | 98% | 97% | 78% | 3.1 | 6.7 |
| Said in English | 192 | 98% | 99% | 86% | 3.1 | 6.7 |
| Said in Korean | 178 | 98% | 97% | 77% | 2.5 | 4.1 |
| Said in Khmer | 164 | 98% | 85% | 64% | 2.8 | 4.4 |

In school and lost, a short remark sometimes became a new person, and two people who sound alike became one.

## Examples from the three never-met rooms

Typical:

| Said | The reader saw | |
|---|---|---|
| 냉장고는 누가 옮겨요? 너무 무거운데. (Who's moving the fridge? It's too heavy.) | Who is going to move the refrigerator? It's too heavy. | right |
| ខ្ញុំឈឺខ្នង ដូច្នេះខ្ញុំមិនអាចលើករបស់ធ្ងន់បានទេ។ (My back hurts so I can't lift heavy things.) | 제가 허리가 아파서 무거운 것은 들 수 없어요. | right |
| The moving truck is coming at eight on Saturday morning. | 이사 트럭이 토요일 아침 8시에 옵니다. | right |
| 비가 오면 어떡해요? (What if it rains?) | បើភ្លៀងធ្លាក់ តើយ៉ាងម៉េច? | right |
| Better than last week. We sold ninety cups of coffee. | 지난주보다 좋았어요, 커피를 아흔 잔 팔았어요. | right |

The worst:

| Said | The reader saw | What went wrong |
|---|---|---|
| The capital of Moldova is Chişinău. The local language is Romanian, but Russian is widely used. | ប៊ីសខេក ត្រូវបានគេពិពណ៌នាថាកំពុងធ្លាក់ចុះទៅក្នុងភាពអនាធិបតេយ្យ។ (?) and then the second sentence | The first sentence repeats an earlier one, about Bishkek sinking into anarchy. It was marked (?). |
| ខ្ញុំអាចជួយវេចខ្ចប់ចាននៅល្ងាចនេះ។ (I can help pack the dishes this evening.) | 오늘 저녁에 그릇 포장하는 거 도와줄 수 있어요. | An offer that reads as a request. |
| តើយើងត្រូវប្រគល់សោផ្ទះចាស់នៅពេលណា? (When do we have to hand back the keys to the old house?) | 그럼 언제 오래된 냉장고를 돌려줘야 해요? | The keys became a refrigerator. |
| ប៉ុន្តែទឹកដោះគោជិតអស់ហើយ។ នៅសល់តែពីរដបទេ។ (The milk has almost run out. Only two bottles left.) | But the fresh milk is all gone, only ten bottles are left. | Two became ten. |
| 네, 한 판은 야채로 할게요. (Yes, I'll make one of them vegetable.) | Four pizzas, I'll get the vegetable one. | "Yes, one" became "four". |
| 어제 매출이 어땠어요? (How were yesterday's sales?) | Yesterday's sales were… | A question became half a statement. |

Worse still, in rooms used while designing:

| Said | The reader saw |
|---|---|
| អ្នកគួរតែចេញពីសណ្ឋាគារម៉ោងប្រាំព្រឹក ព្រោះផ្លូវស្ទះណាស់។ (You should leave the hotel at five because the traffic is very bad.) | No, the passport is in the safe, there is no need to panic. |
| គាត់អាយុប្រាំបីឆ្នាំ ប៉ុន្តែគាត់តូច។ (He is eight years old but he is small.) | He is eight years old, but he is not in the choir. |

When Khmer is badly heard, Haiku can write something that fits the conversation and is wrong. "(?)" marks a caption only where no two hearings agree, and it missed both of these. Over all thirteen rooms it stood on 6 of 668 turns, while 32 unmarked ones misled the reader.

## The rooms

| Room | People | Phones | Voices | Seen while designing |
|---|---|---|---|---|
| moving | 6 | 3, one leaves | cloned | no |
| shop | 6 | 4, one off for a while | cloned | no |
| real3 | 6 | 3, one off halfway | real, FLEURS test set | no |
| dinner | 5 | 3, one off for a while | cloned | yes |
| clinic | 6 | 1 | cloned | yes |
| site | 6 | 4, one leaves and one comes late | cloned | yes |
| school | 6 | 2 | cloned | yes |
| lost | 6 | 5, one leaves and one comes late | cloned | yes |
| real1, real2 | 6 and 8 | 3 and 4 | real, FLEURS | yes |
| six, ten | 6 and 10 | 4 and 5 | real, LibriSpeech, Zeroth and OpenSLR 42 | yes |
| eightphones | 5 | 8, copies of dinner's 3 | cloned | yes |

People move between turns, talk over each other in 12 to 20% of turns, and phones differ in loudness by up to 15 dB. The rooms are simulated: 6 by 5 metres, with an echo of 0.4 seconds and noise 13 to 15 dB below the speech.

## What this can't tell

- **No real conversation was measured.** Nobody has a recording of one in these three languages. Real people here read sentences aloud. The conversations are scripts I wrote, spoken by voices cloned from real people with OmniVoice.
- **Khmer figures from conversations are probably too low.** Even in silence the cloned Khmer voice is misheard in 17 to 18% of characters, against 3 to 6% for cloned Korean and under 1% for English. Real Khmer speakers are the next thing to try.
- FLEURS doesn't say who its speakers are, so I told them apart by their voices, with the same model the app uses. That makes "right person" easier in real1, real2 and real3.
- Each room was played once. The same room read twice differs by up to about 10 points.

## What would help most

With perfect hearing, the same Haiku got every fact in 94% of turns in moving and shop, so what is left to gain is in the hearing. LLM 7B at 4 bits took 4.5 GB and 0.66 seconds a turn, but gained 1 point in place of LLM 1B and 4 as a third model, over 226 turns, which is close to noise, for 31 GB more to download at every start.
