# Can one rented GPU keep up with the CTC 3B or 7B speech model for 1 to 11 Phones?

Measured 2026-11-21, overnight, from the owner's Mac, in one unattended test. Every figure below comes from that test, and its raw results stay on the owner's Mac in the feasibility results folder. Nothing in the app changed: no new GPU image, no merge, nothing deployed to the Front desk. The 3B and 7B were downloaded onto the rented GPUs, and the GPU listener's pinned speech model and precision were overridden only inside the throwaway test.

In this note, a model's **Phone limit** is the most Phones it kept up with on one GPU in this test. Figures marked **[inferred]** are reasoning from the measurements, not measurements themselves.

## 1. Summary

**Recommendation: adopt neither the CTC 3B nor the CTC 7B, for now.** No model tested keeps up with 6 Phones on one GPU, and none comes near 11. Adopting a bigger model now would lower how many Phones a session can take:

- **CTC 3B v2, half precision:** keeps up with **3 Phones**.
- **CTC 7B v2, half precision:** keeps up with **2 Phones** on the Card the test picked, and **4** on an RTX 4090, a dearer Card that a real session may not be able to get (section 2).
- **CTC 1B v2 (today's model), half precision:** kept up with 4 Phones for 3 minutes but fell behind at 4 in the 10-minute run. **[inferred]** It dependably keeps up with 3, though 3 was only played for 3 minutes and the test itself recorded its limit as 4.

Within those limits the bigger models are fast enough. At every Phone count they kept up with, words showed up at most 0.7 s later than with today's listener at the median, and the worst minute was under 2 s, which feels like today. So for meetings of 1 or 2 Phones the 7B is a real option, and only the Bench can say whether its words are better (out of scope here).

**Secondary finding: today's listener itself probably falls short of 6 Phones.** **[inferred]** Today's GPU listener (CTC 1B v2, full precision) was not put through the ladder, but its fast estimate is 3 Phones, and on this Card the fast estimate came out about one Phone too high for every model that was. So it probably keeps up with about **2**. If that holds, raising the Phone limit should come before changing the model's size (section 7).

| Model, precision | Card | Phone limit | Extra delay at the limit (median / worst minute) | Peak GPU memory |
|---|---|---|---|---|
| CTC 1B v2, half | RTX PRO 4500 Blackwell, 32 GB, $0.72/h | 4 for 3 min; **3** to stay ahead [inferred] | +0.18 s / +1.77 s at 4; the 10-min run at 4 fell behind | 3.2 GiB |
| CTC 3B v2, half | RTX PRO 4500 Blackwell, 32 GB, $0.72/h | **3** | +0.70 s / +1.93 s (10-min run) | 7.2 GiB |
| CTC 7B v2, half | RTX PRO 4500 Blackwell, 32 GB, $0.72/h | **2** | +0.15 s / +0.20 s (10-min run) | 13.9 GiB |
| CTC 7B v2, half | RTX 4090, 24 GB, $0.89/h, tried because the 7B fell short | **4** | +0.68 s / +0.99 s (10-min run) | 14.3 GiB of 24 |
| CTC 1B v2, full (today) | RTX PRO 4500 Blackwell | not laddered; fast estimate 3 | n/a | 4.8 GiB |
| CTC 3B v2, full | RTX PRO 4500 Blackwell | not laddered; fast estimate 2 | n/a | 12.5 GiB |

The test took **135.5 minutes** and cost **$1.64** over two rentals, finished every planned step and stayed inside its own spending limit (section 10).

## 2. How it was measured

- **Playing a real session on the real clock.** Each step played Test clip audio as N Phones into a real session on the GPU listener, through Grid runs, the Diarizer, Saved lines and picking. Each Phone played a different Test clip Phone's audio, joined end to end, and every Phone was heard: the worst case the app can meet.
- **Speech-to-words** for a Grid run is how late it was queued, plus how long it waited, plus how long the speech model took, taken from the app's own timing records, minute by minute.
- **Today's listener** is the CTC 1B v2 at full precision with the Diarizer, playing 1 Phone on the same Card. In this test its median speech-to-words was **0.155 s**; an earlier smoke test (a short first check that everything works end to end) on a different Card gave 0.18 s. "Extra delay" is how much later words showed up than today's listener.
- **Keeping up** means two things held. First, Grid run waiting did not keep growing: the last full minute's median was not more than 1 s above the first minute's. Second, no minute's median speech-to-words was more than 5 s above today's listener. The 5 s only decides when to stop climbing. **2 s is marked "feels like today"** and the judgement is left to the owner. A count was cut short once waiting had clearly grown for two minutes in a row.
- **Ladder:** 1, 3, 5, 7, 9 and 11 Phones, 3 real minutes each, stopping at the first count that fell behind. Then the count between the highest count kept up with and the first that fell behind. Then 10 minutes at the highest count kept up with.
- **Fast estimate:** each model heard 60 s of one Phone's Test clip audio, 120 Grid runs back to back, plus the Diarizer. The GPU seconds this costs per second of Phone audio gives an optimistic Phone limit. It leaves out Saved lines and everything around the models, and on the first Card it came out about one Phone too high against every ladder.
- **How the test chose its Card:** its own fixed rule, the cheapest Card with at least 24 GB at or under $1/h, trying the storage volume's data center first. A session's Card picker does not use a fixed memory size; it rents by what the GPU listener says it needs (ADR 130). The RTX 4090 at $0.34/h and the RTX 5090 at $0.69/h were offered but could not be started. The GPU rented was a **32 GB RTX PRO 4500 Blackwell** (secure cloud, in the storage volume's data center, $0.72/h). The 32 GB does not change the memory answer, since every model at half precision fits in 24 GB with room to spare, but it is a different and somewhat faster Card than the 24 GB RTX PRO 4000 of the earlier memory test.
- **Second GPU:** the 7B kept up with fewer than 6 Phones on the first GPU, so the test rented an **RTX 4090** (24 GB, secure cloud, $0.89/h). None was free in the storage volume's data center, so it was rented **outside that data center**, about 10 minutes after asking. A real session's GPU must attach its storage volume, so in the earlier build it could only use Cards in that data center; a session might not get an RTX 4090 at all. There the 7B's ladder started from its fast estimate on that Card (4 Phones).

## 3. Extra delay at every Phone count

Extra delay is the median over the whole count, then the worst single minute, in seconds above today's listener. ✓ = feels like today (2 s or less at the median). "GPU busy" is the GPU's own busy reading, averaged over the count; it is a noisy reading. "Hearing" is the share of played time the speech model and Diarizer spent hearing, from the app's timing records.

**CTC 1B v2, half precision, RTX PRO 4500 Blackwell**

| Phones | Played | Kept up | Extra: median / worst minute | GPU busy / hearing |
|---|---|---|---|---|
| 1 | 3 min | yes ✓ | −0.02 / −0.02 | 1% / 14% |
| 3 | 3 min | yes ✓ | +0.04 / +0.05 | 5% / 31% |
| 5 | 3 min | **no** | +16.56 / +29.36 | 15% / 45% |
| 4 | 3 min | yes ✓ | +0.18 / +1.77 | 14% / 35% |
| 4 | 10 min, stopped after 3 | **no** | +2.08 / +4.01 | 14% / 38% |

**CTC 3B v2, half precision, RTX PRO 4500 Blackwell**

| Phones | Played | Kept up | Extra: median / worst minute | GPU busy / hearing |
|---|---|---|---|---|
| 1 | 3 min | yes ✓ | +0.00 / +0.01 | 15% / 17% |
| 3 | 3 min | yes ✓ | +0.36 / +1.51 | 21% / 47% |
| 5 | 3 min | **no** | +59.37 / +93.39 | 25% / 45% |
| 4 | 3 min | **no** | +36.18 / +55.37 | 26% / 42% |
| 3 | 10 min | yes ✓ | +0.70 / +1.93 | 23% / 48% |

**CTC 7B v2, half precision, RTX PRO 4500 Blackwell**

| Phones | Played | Kept up | Extra: median / worst minute | GPU busy / hearing |
|---|---|---|---|---|
| 1 | 3 min | yes ✓ | +0.05 / +0.06 | 53% / 24% |
| 3 | 3 min | **no** | +20.82 / +44.87 | 37% / 46% |
| 2 | 3 min | yes ✓ | +0.15 / +0.17 | 47% / 42% |
| 2 | 10 min | yes ✓ | +0.15 / +0.20 | 41% / 42% |

**CTC 7B v2, half precision, RTX 4090**

| Phones | Played | Kept up | Extra: median / worst minute | GPU busy / hearing |
|---|---|---|---|---|
| 4 | 3 min | yes ✓ | +0.27 / +0.33 | 48% / 42% |
| 5 | 3 min | **no** | +20.05 / +34.54 | 49% / 41% |
| 4 | 10 min | yes ✓ | +0.68 / +0.99 | 49% / 44% |

Counts 7, 9 and 11 were never reached: every model fell behind at 5 or fewer. In the 3-minute counts that fell behind, waiting grew by about 14 to 50 s a minute, so those were clear failures. The edge was not always that sharp: the CTC 1B at half precision fell behind slowly at 4 Phones in the 10-minute run (section 4), and the CTC 3B at 3 Phones drifted up and then recovered.

How long a Saved line took to show, named, after its speaker's last word, minute by minute: 1.0–1.2 s for today's listener at 1 Phone; in the 10-minute runs, 1.3–1.5 s for the 7B at 2 Phones, 2.0–2.8 s for the 7B at 4 Phones on the RTX 4090, and 1.6–4.2 s for the 3B at 3 Phones.

## 4. Drift in the 10-minute runs

- **CTC 3B v2 at 3 Phones:** kept up, but it is the least comfortable. Speech-to-words went from 0.34 s in the 1st minute to 1.26 s in the 10th, peaking at 1.77 and 2.09 s (+1.61 and +1.93 s extra) in the 4th and 5th minutes, then easing back to 0.71 s in the 6th. Waiting went from 0.13 to 0.83 s, under the 1 s that counts as clear growth. GPU busy went from 17% to 25%. Memory didn't creep: 6,289 MiB after loading, 6,451 MiB at most. Peak temperature was 53 °C.
- **CTC 7B v2 at 2 Phones (RTX PRO 4500):** flat. Speech-to-words was 0.34 s in the 1st minute and 0.31 s in the 10th; waiting went from 0.14 to 0.04 s. Memory was 12,820 MiB after loading and 12,982 MiB at most. Peak temperature was 55 °C.
- **CTC 7B v2 at 4 Phones (RTX 4090):** flat. Speech-to-words was 0.92 s in the 1st minute and 0.94 s in the 10th, with the worst minute 1.15 s. Memory was 12,796 MiB after loading and 12,936 MiB at most. Peak temperature was 68 °C, steady.
- **CTC 1B v2, half precision, at 4 Phones:** fell behind slowly. Waiting went from 0.49 s in the 1st minute to 3.75 s in the 2nd, about 3.3 s more a minute, and was still climbing in the 3rd, so the run was stopped after 3 of its 10 minutes. Its median extra delay was +2.08 s, and speech-to-words went from 0.82 to 4.17 s. Its 3-minute count at 4 had kept up only just: its 1st minute was +1.77 s.

No model's memory grew during a run, and no GPU slowed as it warmed.

## 5. Peak memory and loading

| Model, precision | Peak GPU memory, whole step | Most the model itself held | Load time |
|---|---|---|---|
| CTC 1B v2, full (today) | 4,960 MiB (4.8 GiB), from the 1-Phone live run; 4,896 MiB in the fast estimate | — | 14.5 s |
| CTC 1B v2, half | 3,273 MiB (3.2 GiB) | 2,438 MiB | 14.3–15.6 s |
| CTC 3B v2, half | 7,351 MiB (7.2 GiB) | 6,454 MiB | 15.6–17.7 s |
| CTC 7B v2, half, RTX PRO 4500 | 14,185 MiB (13.9 GiB) | 12,983 MiB | 61–95 s |
| CTC 7B v2, half, RTX 4090 | 14,657 MiB (14.3 GiB of 24.0) | 12,937 MiB | 19 s |
| CTC 3B v2, full (estimate only) | 12,820 MiB (12.5 GiB) | 12,389 MiB | 26 s |

All memory figures include the Diarizer, which stays at full precision. The 7B at half precision leaves about 9.7 GiB free on a 24 GB GPU. At full precision it does not fit a 24 GB GPU at all: it ran out of memory while loading in the earlier memory test. Every count checked that the precision asked for was really the one loaded, and all of them matched. The 7B's load time varied a lot by Card, 61–95 s on the RTX PRO 4500 against about 19 s on the RTX 4090, and on a session's GPU it would add to the time before the session is ready.

## 6. Fast estimates, and what limits the Phone count

| Model, precision, Card | Seconds of audio heard per second | Grid run median | GPU seconds per Phone second | Estimated limit | Measured limit |
|---|---|---|---|---|---|
| 1B full, RTX PRO 4500 | 4.83 | 0.103 s | 0.256 | 3 | not laddered |
| 1B half, RTX PRO 4500 | 7.75 | 0.061 s | 0.184 | 5 | 4 (3 to stay ahead) |
| 3B half, RTX PRO 4500 | 5.59 | 0.089 s | 0.241 | 4 | 3 |
| 7B half, RTX PRO 4500 | 3.85 | 0.127 s | 0.316 | 3 | 2 |
| 3B full, RTX PRO 4500 | 2.29 | 0.217 s | 0.491 | 2 | not laddered |
| 7B half, RTX 4090 | 4.69 | 0.106 s | 0.249 | 4 | 4 |

Every count that fell behind did so with the GPU's own busy reading at 14–49%, and the models hearing for 38–46% of the time. The CTC 1B at half precision fell behind at 5 Phones with the GPU 15% busy. The busy reading is noisy, so this is a hint, not proof. **[inferred]** The GPU's raw speed is probably not the only thing that sets the limit. The speech model and the Diarizer hear one Grid run at a time, and the work around each run, such as preparing audio and reading out words, adds to every run whatever the model's size. That would explain why the CTC 1B at half precision, whose Grid runs take 40% less time, gains only about one Phone. If so, the cheapest route to 6 Phones may lie in that per-run work rather than in a bigger Card or a different model size. This test did not measure it directly, and changing the Hearing grid's spacing was out of scope.

## 7. Today's listener at full and half precision

This is the secondary finding from section 1. Today's GPU listener, the CTC 1B v2 at full precision, was only played at 1 Phone (it kept up, 0.155 s) and given a fast estimate. On this Card its fast estimate is **3 Phones**, against **5** for the same model at half precision, which needs 28% less GPU time per Phone second and 40% less memory (fast-estimate peaks of 4,896 and 2,958 MiB). **[inferred]** Since the fast estimate came out about one Phone too high for every model laddered on this Card, today's listener probably keeps up with about **2 Phones**, not 6. That is still to be measured, but if it holds, a 6-Phone meeting is already beyond today's GPU listener, whatever model size is chosen.

## 8. Does half precision change the words?

On the same 120 Grid runs of the same audio, the CTC 1B v2's words at full and half precision differed by **36 word edits in 1,837 words, 1.96%**, and 26 of the 120 Grid runs differed. Three readings of this check exist: **2.23%** in the earlier memory test, **2.6%** in a dry run of this test, and **1.96%** in this test, each on whatever Card was rented. The rule that would have sent the CTC 3B v2 at full precision through the whole ladder (over 2%) was applied to this test's own reading, 1.96%, so it did not run and got only its fast estimate: 2 Phones, 12.5 GiB. The readings sit on both sides of the line.

**Caveat:** Grid runs overlap. Each one hears the 10 s ending at its point on the Hearing grid, every 0.5 s, so each moment of audio is heard by about 20 Grid runs. One word that half precision hears differently is therefore counted once in every Grid run that contains it. The differences are a handful of distinct spots: single garbled words such as "a mas" and "amas", or "hade" and "hide". The real rate per moment of speech is far below 2%. Only scoring on the Bench can say whether it matters.

## 9. Model revisions used

Each model was pinned to one exact published version, so the test can be repeated:

- CTC 1B v2: the pinned `hf-audio/omniasr-ctc-1b-v2` at `9e5b822cfca5bdbb03d8a0d42ff736189e15f5b2`, today's.
- CTC 3B v2: `hf-audio/omniasr-ctc-3b-v2` at `e7483763385b84177e31d6c211ba6e95b3be1688`, Hugging Face's latest on the night.
- CTC 7B v2: `hf-audio/omniasr-ctc-7b-v2` at `c301762661677195556eae00df715d9cd6f73111`, Hugging Face's latest on the night.

## 10. Time, cost and spending limits

| Rental | Card | Billed | Cost |
|---|---|---|---|
| First GPU | RTX PRO 4500 Blackwell, 32 GB, secure, storage volume's data center, $0.72/h | 103.2 min | $1.238 |
| Second GPU | RTX 4090, 24 GB, secure, outside the storage volume's data center, $0.89/h | 27.0 min | $0.400 |
| **This test** | | **135.5 min start to end** | **$1.64** |
| Building the test and its dry runs | | | ≈ $1.36 |
| **All of it** | | | **≈ $3.00** |

The first GPU took 12 minutes to come up, and the RTX 4090 about 10 minutes, including one round of no stock. Every planned step ran; the test did not stop early.

The owner set two limits for this test alone, separate from the app's Price limit and Ceiling. The **test's spending limit**, $4 or 4 hours, was soft: past it, the test would only go on starting planned steps while every step so far had finished cleanly with its results home. The **test's own hard stop**, $8 or 8 hours, was set as every GPU's own self-ending timer and as the most the test would start steps for. The spending limit was not reached. Both GPUs were ended by the test and confirmed gone on RunPod.

## 11. What adopting a winner would take

If a bigger model is ever chosen, after the Phone limit itself is raised and the Bench shows its words are worth it:

- **A larger GPU image.** The 3B adds about 12 GB and the 7B about 26 GB, which may break free image building and slow every start, against the ADR "A GPU starts from a ready-made GPU image that holds everything but the app's code". Its reserve option, keeping the models on the storage volume, may become necessary.
- **One new pinned pair, not a switch.** ADR 130 makes a listener one known pair of models, so the GPU listener's pair would change to that model at half precision, and it would state its new memory need for the Card picker (ADR 130).
- **Re-tuning.** All tuning describes the current GPU listener (ADR 140, ADR 130), so the Bench's listening must be redone on RunPod. The gap to the Mac listener would also widen, and ADR 130 says the Mac listener is removed the first time keeping it blocks a change.

## 12. What to do next

1. Put today's GPU listener (CTC 1B v2, full precision) through the same Phone ladder, to confirm the secondary finding (section 7).
2. If it falls short of 6, find why counts fall behind with the GPU well under fully busy (section 6), and raise the Phone limit there. That work comes before any model-size change.
3. Only then, if the Bench shows the 3B or 7B hears enough better, weigh adopting one at half precision, with the costs in section 11.

## 13. The 3B at half precision on a 16 GB Card, with Shared trips

Measured 2026-11-21 on one Bench rental, an RTX 5080 (16 GB, 15.5 GiB usable, community, $0.39/h), after the 3B at half precision became the GPU listener's speech model. The Diarizer stays at full precision. Shared trips here are windows of white noise heard in one batch, the way the GPU listener hears one trip; memory is what the machine-learning library held at its peak and reserved.

| What was held | Peak held | Reserved |
|---|---|---|
| The 3B at half precision and the Diarizer, loaded (8.6 s) | 6.14 GiB | — |
| plus 10 Diarizer streams | 6.18 GiB | — |
| a trip of 10 Phone beats, 4 s windows (0.19 s) | 6.64 GiB | 7.04 GiB |
| 20 beats, 4 s (0.38 s) | 7.13 GiB | 8.14 GiB |
| 20 beats, 6 s (0.54 s) | 7.62 GiB | 9.43 GiB |
| 20 beats, 10 s (0.91 s) | 8.60 GiB | 12.18 GiB |

The whole card showed 12.5 GiB in use after the largest trip. Conclusion: a 16 GB Card holds the 3B at half precision with a trip of the most Phone beats a trip carries (20) at windows up to 10 s, so 16 GB is the GPU listener's memory need. The 3B at full precision ran out of memory loading beside the half-precision copy still held in the same process, so it wasn't measured alone here; its 12.5 GiB at one Phone (section 5) plus a full trip at twice the size needs a 24 GB Card. The same rental replayed 1 minute of one-Phone Test clips through a whole session: 16 Saved lines, with words such as "yeah i think you will tell it in your presentation as well just which function you have and".
