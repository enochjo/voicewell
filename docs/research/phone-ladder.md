# The Phone ladder: how many Phones one GPU keeps up with

**Conclusion: after the cheaper work around the models (#813 to #818), one GPU keeps up with 17 Phones on a 5.1-core RTX 2000 Ada and with every count played, up to 24, on a 23.8-core RTX 5080, where before it kept up with 5 to 10. What limits a trip now is the GPU's own work, growing with each Phone; the CPU's preparing and reading out are 1–4% of a trip, so the CPU and the GPU taking turns is no longer where the time is lost.**

The Phone ladder plays 1 Phone, then 2, and so on up to 10, each count live for 3 minutes through a whole session on a rented GPU. Since #799's follow-up every Phone hears the same speech in one room, each at its own level and noise and, but the first, on its own made-up offset and drift, as a meeting's Phones do, and the ladder shows whether the Clock match placed every Phone while it played and how soon. The baseline below was played before the Clock match gated hearing (#796), with every Phone playing a different stretch of the Test clip set's audio, so every Phone was heard and none alike; it stays valid for the hearing of that day. It stops climbing once a count's worst minute falls more than 5 s behind 1 Phone, since more Phones would only fall further. Each new measurement is added below as its own run.

**Speech to words** is how late a Grid run was queued after its audio arrived, plus its waiting and its hearing, in seconds. **Behind** is how much later than 1 Phone's median. A count whose waiting grows from its first minute to its last is falling ever further behind.

**The ladder on the #797 rental (`shared-trips.md`) is invalid:** its Phones each played different audio, so the Clock match placed none but the first and the rest were heard only after the session ended.

## Baseline, 2026-11-21: the hearing of that day

Today's hearing: the CTC 1B v2 speech model at full precision with the Diarizer, every Phone making its own Grid run every 0.5 s on the 10 s ending there (Times heard 20). Played on an **RTX PRO 4000 Blackwell, 24 GB, secure, $0.57/h**, the cheapest Card under the Price limit that RunPod placed. The rental ran 17.4 minutes and cost about **$0.17**; the GPU was ended and confirmed gone.

| Phones | Speech to words: median / worst minute | Behind 1 Phone: median / worst minute | Waiting: first / last minute | Saved line shown after its last word |
|---|---|---|---|---|
| 1 | 0.15 / 0.15 | +0.00 / +0.00 | 0.00 / 0.00 | 1.15 |
| 2 | 0.22 / 0.24 | +0.07 / +0.09 | 0.01 / 0.01 | 1.28 |
| 3 | 0.27 / 0.28 | +0.12 / +0.13 | 0.12 / 0.12 | 1.45 |
| 4 | 6.16 / 12.77 | +6.01 / +12.61 | 1.52 / 12.56 | 10.85 |

5 to 10 Phones were not played. At 4 Phones speech to words went from 1.7 s in the first minute to 6.6 s in the second and 12.8 s in the third, about 5.5 s more each minute, while one Grid run's hearing itself stayed at a median of 0.13 s, as at 2 and 3 Phones.

This is one Phone more than the overnight measurements guessed for today's listener ([larger-speech-models-on-one-gpu.md](larger-speech-models-on-one-gpu.md), section 7, about 2 Phones), on a different Card, and far short of 10.

## 2026-11-21: Shared trips, 4 s heard twice, the 3B at half precision

The hearing after #790's shots: every Phone heard in one Shared trip per beat on the session's clock, a 4 s window heard twice, so a beat every 2 s, and the CTC 3B v2 at half precision with the Diarizer. Every Phone heard the same speech in one room. Played on an **RTX A5000, 24 GB, secure, $0.27/h**. The cheaper Cards above it were taken, and an RTX 3090 that RunPod did place never came up within 15 minutes and was ended. The run took 42.3 minutes in all, about **$0.19** at the A5000's price. The GPUs were ended and confirmed gone.

| Phones | Speech to words: median / worst minute | Behind 1 Phone: median / worst minute | Waiting: first / last minute | Saved line shown after its last word | Placed, last after |
|---|---|---|---|---|---|
| 1 | 0.44 / 0.44 | +0.00 / +0.00 | 0.00 / 0.00 | 2.83 | 1 of 1, 0.0 s |
| 2 | 0.47 / 0.50 | +0.04 / +0.06 | 0.00 / 0.00 | 3.15 | 2 of 2, 5.2 s |
| 3 | 0.67 / 0.74 | +0.24 / +0.30 | 0.00 / 0.03 | 3.53 | 3 of 3, 5.3 s |
| 4 | 1.13 / 1.17 | +0.69 / +0.73 | 0.15 / 0.21 | 3.78 | 4 of 4, 5.2 s |
| 5 | 1.65 / 1.91 | +1.22 / +1.47 | 0.31 / 0.15 | 4.26 | 5 of 5, 5.3 s |
| 6 | 14.65 / 17.75 | +14.21 / +17.31 | 4.27 / 11.68 | 26.45 | 6 of 6, 5.6 s |

7 to 10 Phones were not played. Every Phone was placed within about 5 s, so every count measured live hearing.

- Up to 5 Phones it keeps up, within 2 s of 1 Phone.
- At 6 its waiting grows from 4 s in the first minute to 12 s in the last.
- From 3 Phones on, each Phone adds about 0.5 s to a beat's trip, so a trip every 2 s holds about 5.
- One window's hearing already takes about 0.4 s at 1 Phone, which seems far more than the speech model's work. Where that time goes, and so whether 10 Phones can be reached, needs a profile on a GPU (`windows-and-speech-models.md`).

## 2026-11-21: the same hearing, with each Shared trip's time split (#812)

The same hearing as the run above, now writing where each Shared trip's time goes as App log entries, played on an **RTX 5080, 16 GB, community, $0.39/h** with 23.8 cores; every cheaper Card under the Price limit was taken. The rental ran 40.6 minutes and cost about **$0.26**; the GPU was ended and confirmed gone.

| Phones | Speech to words: median / worst minute | Behind 1 Phone: median / worst minute | Waiting: first / last minute | Saved line shown after its last word | Placed, last after |
|---|---|---|---|---|---|
| 1 | 0.18 / 0.18 | +0.00 / +0.00 | 0.00 / 0.00 | 2.52 | 1 of 1, 0.0 s |
| 2 | 0.17 / 0.17 | -0.00 / -0.00 | 0.00 / 0.00 | 2.54 | 2 of 2, 5.1 s |
| 3 | 0.18 / 0.18 | +0.00 / +0.00 | 0.00 / 0.00 | 2.59 | 3 of 3, 5.1 s |
| 4 | 0.23 / 0.23 | +0.05 / +0.06 | 0.07 / 0.00 | 2.62 | 4 of 4, 5.1 s |
| 5 | 0.28 / 0.30 | +0.11 / +0.12 | 0.04 / 0.07 | 2.79 | 5 of 5, 5.2 s |
| 6 | 0.36 / 0.37 | +0.18 / +0.19 | 0.04 / 0.06 | 2.84 | 6 of 6, 5.2 s |
| 7 | 0.44 / 0.45 | +0.26 / +0.28 | 0.04 / 0.08 | 3.05 | 7 of 7, 5.1 s |
| 8 | 0.47 / 0.51 | +0.29 / +0.33 | 0.08 / 0.08 | 3.14 | 8 of 8, 5.2 s |
| 9 | 0.55 / 0.58 | +0.38 / +0.40 | 0.09 / 0.06 | 3.19 | 9 of 9, 5.2 s |
| 10 | 0.60 / 0.64 | +0.43 / +0.46 | 0.08 / 0.09 | 3.23 | 9 of 10, 5.2 s |

Every count kept up, 10 Phones within 0.5 s of 1 Phone; at 10 one Phone was never placed, so that count heard 9 live. The A5000 run above fell behind at 6 with the same hearing, so how many Phones one GPU keeps up with depends heavily on the Card and the machine around it.

Where the median Shared trip's time went, in seconds, and how busy the CPU (share of the cores offered) and the GPU (share of time the trips kept it working) were:

| Phones | Trips | Trip | Waited for Phones | Behind the trip before | CPU preparing | GPU | Reading out | Biggest share | CPU busy | GPU busy |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 96 | 0.133 | 0.000 | 0.000 | 0.007 | 0.106 | 0.019 | GPU | 6% | 5% |
| 2 | 191 | 0.129 | 0.000 | 0.000 | 0.006 | 0.088 | 0.019 | GPU | 12% | 9% |
| 3 | 283 | 0.170 | 0.000 | 0.070 | 0.005 | 0.089 | 0.011 | GPU | 17% | 14% |
| 4 | 287 | 0.187 | 0.000 | 0.056 | 0.006 | 0.099 | 0.012 | GPU | 20% | 16% |
| 5 | 296 | 0.220 | 0.001 | 0.040 | 0.007 | 0.117 | 0.021 | GPU | 24% | 20% |
| 6 | 289 | 0.312 | 0.003 | 0.042 | 0.009 | 0.142 | 0.022 | GPU | 26% | 23% |
| 7 | 286 | 0.381 | 0.005 | 0.034 | 0.009 | 0.143 | 0.022 | GPU | 26% | 26% |
| 8 | 287 | 0.438 | 0.029 | 0.032 | 0.012 | 0.203 | 0.032 | GPU | 32% | 30% |
| 9 | 286 | 0.434 | 0.041 | 0.023 | 0.014 | 0.227 | 0.041 | GPU | 35% | 34% |
| 10 | 289 | 0.544 | 0.007 | 0.018 | 0.012 | 0.183 | 0.032 | GPU | 34% | 33% |

**Conclusion: at every Phone count the GPU's own work is the biggest share of a trip, about two thirds of it; the CPU's preparing is about 5% and reading out about 15%, and neither the CPU nor the GPU was more than about a third busy.**

- The GPU's work grows with the Phones a trip carries: by trip size at 10 Phones, about 0.10 s for one Phone, 0.36 s for five and 0.55 s for eight, roughly 0.06 s more per Phone. That time includes each Phone's Diarizer steps, still heard one Phone after another, each a small step on its own, so it is the per-Phone GPU work, not the speech model's one batched step, that grows.
- Trips rarely carried every Phone. At 2 Phones every trip carried one, and at 10 the trips carried 1 to 9, most often 1, 3 or 5. The Phones' made-up clocks set their beats more than a second apart in wall time, more than a trip waits for a late Phone, so the Phones split into groups that each make their own trip.
- Waiting behind the trip before stays small while a count keeps up, growing only where trips of different groups queue behind one another.
- Timing costs nothing measurable: on the same GPU, 40 trips of 5 Phones heard three times each took a median 410.7 ms timed and 407.7 ms with the hearing before timing (means 396.2 and 396.1 ms), and the guesses and Diarizer output were identical.

## 2026-11-22: the machine-learning library's CPU threads held to the machine's cores (#813)

Left alone, the machine-learning library sized its CPU thread pools by the whole host's cores: on this rental 24 threads, though the machine offered 5.1 cores. Hearing now holds them to the cores the machine really offers, 5 here. Both runs were played on one **RTX 2000 Ada Generation, 16 GB, secure, $0.24/h**, 5.1 cores on a 48-core host, first with the threads left alone, then held, 1 minute per count. The rental, with the hearing checks below, ran about 48 minutes and cost about **$0.19**; the GPU was ended and confirmed gone.

| Phones | Speech to words, before / after | Saved line shown after, before / after | Trip, before / after | GPU, before / after | CPU busy, before / after | GPU busy, before / after |
|---|---|---|---|---|---|---|
| 1 | 0.21 / 0.19 | 2.58 / 2.55 | 0.161 / 0.143 | 0.135 / 0.117 | 12% / 5% | 8% / 6% |
| 2 | 0.26 / 0.20 | 2.89 / 2.76 | 0.223 / 0.165 | 0.174 / 0.113 | 23% / 9% | 15% / 11% |
| 3 | 0.37 / 0.28 | 2.83 / 2.70 | 0.303 / 0.211 | 0.141 / 0.112 | 35% / 15% | 23% / 17% |
| 4 | 0.56 / 0.33 | 3.03 / 2.95 | 0.322 / 0.234 | 0.188 / 0.124 | 41% / 17% | 31% / 21% |
| 5 | 0.56 / 0.42 | 3.31 / 3.12 | 0.386 / 0.354 | 0.196 / 0.180 | 41% / 19% | 30% / 29% |
| 6 | 0.79 / 0.52 | 3.56 / 3.27 | 0.592 / 0.406 | 0.191 / 0.201 | 55% / 23% | 44% / 33% |
| 7 | 0.95 / 0.59 | 3.61 / 3.54 | 0.505 / 0.424 | 0.207 / 0.255 | 56% / 27% | 46% / 35% |
| 8 | 1.16 / 0.70 | 4.09 / 3.35 | 0.840 / 0.548 | 0.458 / 0.270 | 73% / 30% | 62% / 39% |
| 9 | 2.79 / 0.84 | 7.39 / 3.79 | 1.837 / 0.552 | 1.094 / 0.354 | 77% / 33% | 74% / 47% |
| 10 | 5.65 / 0.98 | 11.98 / 4.23 | 5.071 / 0.671 | 1.253 / 0.374 | 70% / 38% | 70% / 57% |

**Conclusion: holding the library's threads to the machine's cores roughly halves the CPU's busy share at every count, and on a 5.1-core machine takes the Phones kept up with from 8 to 10.**

- Before, 9 Phones fell 2.6 s behind 1 Phone and 10 fell 5.5 s behind, with waiting growing to 3 s; after, 10 Phones stayed within 0.8 s of 1 Phone, waiting 0.2 s.
- The GPU's own share shrank too, most at 8 to 10 Phones: what is timed as the GPU's work includes the CPU handing work to it, which the extra threads had slowed.
- The CPU's preparing and reading out barely moved; the gain is the threads no longer fighting over the cores.
- Hearing the Test clip set through hearing's front door on the same GPU gave identical top 16 guesses and chances of speech before and after, and each run repeated gave identical output. The Diarizer's output moved by at most 0.0001, smaller than between two Cards, with no chance crossing one half. The Recorded hearings were remade, and the Bench's scores were identical with the old and the new.
- The Test clip set's hearing took 225 and 228 s held, against 258 and 263 s before.

## 2026-11-22: after the cheaper work around the models (#819)

The hearing of the #812 run with all of #813 to #818 in: the library's CPU threads held to the machine's cores, the GPU picking the top 16 guesses, the GPU preparing the Diarizer's view of the sound, the Diarizer hearing every Phone together in the trip, recognising a voice in its own lane, and following Background noise levels in fewer steps. Speech detection was left one Phone at a time (#818): hearing every Phone's speech detection in one step would save only about 1.5% of a core at 6 Phones, and would mean reworking how hearing takes in each Phone's audio, so it wasn't worth the added complexity. For this run only the ladder's top count was raised from 10 to 24, to find where each machine falls behind; 3 minutes per count, as in #812's run. Played on two rentals at once:

- the same Card type as #812's run, an **RTX 5080, 16 GB, community, $0.39/h**, again with 23.8 cores. It ran 86.0 minutes, about **$0.56**. A first RTX 5080 came up with a broken GPU and was ended before playing, about $0.05 more.
- a small machine like the ones live sessions get, an **RTX 2000 Ada, 16 GB, secure, $0.24/h**, with 5.1 cores, the machine of #813's run. It ran 61.8 minutes, about **$0.25**.

All three GPUs were ended and confirmed gone.

**On the RTX 5080, 23.8 cores**:

| Phones | Speech to words: median / worst minute | Behind 1 Phone: median / worst minute | Waiting: first / last minute | Saved line shown after its last word | Placed, last after |
|---|---|---|---|---|---|
| 1 | 0.22 / 0.22 | +0.00 / +0.00 | 0.00 / 0.00 | 2.63 | 1 of 1, 0.0 s |
| 4 | 0.24 / 0.24 | +0.02 / +0.02 | 0.08 / 0.11 | 2.99 | 4 of 4, 5.2 s |
| 8 | 0.27 / 0.29 | +0.05 / +0.07 | 0.10 / 0.13 | 2.99 | 8 of 8, 5.3 s |
| 10 | 0.31 / 0.33 | +0.09 / +0.11 | 0.14 / 0.09 | 3.14 | 10 of 10, 5.3 s |
| 12 | 0.29 / 0.35 | +0.07 / +0.13 | 0.10 / 0.14 | 3.09 | 10 of 12, 5.5 s |
| 16 | 0.36 / 0.40 | +0.14 / +0.18 | 0.11 / 0.11 | 3.38 | 13 of 16, 57.0 s |
| 20 | 0.49 / 0.51 | +0.27 / +0.29 | 0.14 / 0.15 | 3.87 | 16 of 20, 5.8 s |
| 24 | 0.52 / 0.54 | +0.30 / +0.32 | 0.15 / 0.14 | 3.72 | 18 of 24, 6.0 s |

| Phones | Trips | Trip | Waited for Phones | Behind the trip before | CPU preparing | GPU | Reading out | Biggest share | CPU busy | GPU busy |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 96 | 0.172 | 0.000 | 0.000 | 0.002 | 0.165 | 0.005 | GPU | 1% | 8% |
| 4 | 282 | 0.183 | 0.000 | 0.038 | 0.003 | 0.106 | 0.005 | GPU | 4% | 18% |
| 8 | 300 | 0.230 | 0.034 | 0.026 | 0.003 | 0.136 | 0.007 | GPU | 6% | 22% |
| 10 | 283 | 0.270 | 0.004 | 0.019 | 0.004 | 0.159 | 0.007 | GPU | 6% | 24% |
| 12 | 302 | 0.267 | 0.003 | 0.021 | 0.004 | 0.151 | 0.008 | GPU | 6% | 24% |
| 16 | 304 | 0.317 | 0.041 | 0.018 | 0.005 | 0.161 | 0.009 | GPU | 7% | 27% |
| 20 | 303 | 0.464 | 0.000 | 0.024 | 0.004 | 0.225 | 0.007 | GPU | 10% | 32% |
| 24 | 305 | 0.511 | 0.002 | 0.021 | 0.004 | 0.230 | 0.007 | GPU | 10% | 36% |

Every count from 1 to 24 kept up, and the edge wasn't found. From 11 Phones on, though, the Clock match placed only some of the Phones while they played (18 of 24 at the top), so the highest count heard live was 18, within 0.3 s of 1 Phone, with the GPU about a third busy. The Card's own count of time spent working, read every 0.2 s during 18 to 24 Phones, was 11–47%, in line with the trips' own GPU busy share.

**On the RTX 2000 Ada, 5.1 cores**:

| Phones | Speech to words: median / worst minute | Behind 1 Phone: median / worst minute | Waiting: first / last minute | Saved line shown after its last word | Placed, last after |
|---|---|---|---|---|---|
| 1 | 0.18 / 0.18 | +0.00 / +0.01 | 0.00 / 0.00 | 2.53 | 1 of 1, 0.0 s |
| 4 | 0.35 / 0.36 | +0.17 / +0.18 | 0.08 / 0.08 | 2.85 | 4 of 4, 5.2 s |
| 8 | 0.63 / 0.67 | +0.45 / +0.49 | 0.10 / 0.11 | 3.17 | 8 of 8, 5.2 s |
| 10 | 0.80 / 0.84 | +0.63 / +0.66 | 0.11 / 0.11 | 3.45 | 10 of 10, 5.3 s |
| 12 | 0.94 / 0.97 | +0.76 / +0.80 | 0.12 / 0.14 | 3.70 | 12 of 12, 5.3 s |
| 14 | 1.07 / 1.12 | +0.89 / +0.94 | 0.14 / 0.12 | 4.11 | 14 of 14, 5.4 s |
| 16 | 1.20 / 1.27 | +1.02 / +1.09 | 0.14 / 0.11 | 4.24 | 16 of 16, 5.4 s |
| 17 | 1.35 / 1.48 | +1.17 / +1.30 | 0.16 / 0.14 | 4.40 | 17 of 17, 5.5 s |
| 18 | 3.42 / 5.62 | +3.24 / +5.44 | 0.23 / 3.52 | 8.38 | 18 of 18, 5.5 s |

| Phones | Trips | Trip | Waited for Phones | Behind the trip before | CPU preparing | GPU | Reading out | Biggest share | CPU busy | GPU busy |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 96 | 0.131 | 0.000 | 0.000 | 0.002 | 0.128 | 0.002 | GPU | 3% | 6% |
| 4 | 287 | 0.264 | 0.000 | 0.083 | 0.002 | 0.137 | 0.003 | GPU | 11% | 25% |
| 8 | 289 | 0.547 | 0.040 | 0.045 | 0.003 | 0.285 | 0.006 | GPU | 18% | 44% |
| 10 | 291 | 0.657 | 0.041 | 0.021 | 0.003 | 0.332 | 0.007 | GPU | 24% | 55% |
| 12 | 294 | 0.658 | 0.077 | 0.018 | 0.004 | 0.454 | 0.009 | GPU | 27% | 65% |
| 14 | 295 | 0.760 | 0.076 | 0.021 | 0.004 | 0.549 | 0.011 | GPU | 31% | 78% |
| 16 | 285 | 0.935 | 0.080 | 0.019 | 0.005 | 0.663 | 0.013 | GPU | 37% | 86% |
| 17 | 262 | 1.083 | 0.080 | 0.022 | 0.005 | 0.664 | 0.013 | GPU | 38% | 93% |
| 18 | 159 | 2.193 | 0.126 | 0.676 | 0.009 | 0.982 | 0.021 | GPU | 37% | 97% |

It keeps up with 17 Phones, within 1.3 s of 1 Phone, and falls behind at 18, its waiting growing from 0.2 s in the first minute to 3.5 s in the last. Every Phone was placed at every count.

The GPU busy shares on this machine, here and in #813's run, are the trips' own stopwatch: the share of time the trips kept the GPU working, timed from the CPU's side and so counting the CPU's handing work to the GPU, not the Card's own count of time spent working.

**Against the baseline:**

| | Before the cheaper work | After |
|---|---|---|
| RTX 5080, 23.8 cores | kept up with all 10 played, 0.60 s at 10, GPU a third busy (#812) | kept up with all 24 played (18 heard live), 0.31 s at 10 and 0.52 s at 24, GPU a third busy |
| RTX 2000 Ada, 5.1 cores | 8 Phones with the threads left alone, 10 once held (#813, 1 min a count, top count 10) | 17 Phones, 0.80 s at 10; falls behind at 18 |
| GPU's work per extra Phone in a trip | about 0.06 s on the 5080 | about 0.02–0.03 s on the 5080, about 0.1 s on the 2000 Ada |
| CPU preparing and reading out, share of a trip | 8–20% on the 5080 (0.012 + 0.032 of 0.544 s at 10 Phones) | 1–4% on both machines |

**Conclusion: the CPU and the GPU taking turns is no longer where the time is lost. The CPU's preparing and reading out together are 1–4% of a trip on both machines, so letting the CPU work beside the GPU could save at most that. What limits a trip now is the GPU's own work, which still grows with every Phone a trip carries: on the small machine the trips kept the GPU working 93–97% of the time where it fell behind, by their own stopwatch, and the CPU was never more than 38% busy.**

- The busy CPU and idle GPU the spec started from are gone on the small machine: at 17 Phones the CPU was 38% busy and the GPU 93%. The one GPU of the session's kind now keeps up with more Phones than a session should take.
- On the 5080 the GPU's work per extra Phone fell to between a half and a third of #812's, and speech to words at 10 Phones fell from 0.60 to 0.31 s. On the 2000 Ada a trip of 10 Phones still costs about 0.8 s of the GPU's work, so the Card, not the machine around it, sets the count there.
- Trips still rarely carry every Phone, as in #812's run: on the 2000 Ada at 17 Phones the trips carried 1 to 17, most often 1, 6, 8 or 10, because the ladder's Phones sit on made-up clocks whose beats fall more than a trip waits apart. A live session's Phones, on one shared clock, would share fuller trips, and the GPU's work grows less than one-for-one with a trip's Phones, so these counts are if anything low.
- On the 5080 the Clock match failed to place some Phones from 11 Phones on, though on the 2000 Ada it placed all 18 with the same room. Why is unknown; it limits what the 5080's counts above 10 say about live hearing, and is worth its own look.

## 2026-11-22: whether the CPU and the GPU should work side by side (#820)

**Decision: not built.** Working side by side, the CPU readying the next beat and reading out the last while the GPU hears this one, was to be built only if turn-taking was still where the time is lost and one GPU still fell short of the most Phones a session should take. Neither holds after the cheaper work (#819's run above):

- The CPU's preparing and reading out are 1–4% of a trip on both machines, so overlapping them with the GPU's work could save at most that share.
- One GPU of the session's kind already keeps up with 17 Phones, and every count played on the 5080, more than a session should take.
- Where the small machine fell behind, the trips kept the GPU working 93–97% of the time by their own stopwatch, so there is no idle GPU time left for overlap to fill.

What limits a trip now is the GPU's own work, which grows with each Phone. A further gain would come from making that work cheaper, for example how much the Diarizer re-reads at each step, judged on the Bench, not from overlap. With the GPU now the limit, its idle time is no longer spare capacity a bigger speech model could take for free, so the 7B stays parked (ADR 167).

### Checked with the Card's own count (#811's review)

Hearing now also records the Card's own count of the time it spent working, beside the trips' stopwatch, and times the GPU's work by marks the GPU passes instead of waiting for it at every step. A short ladder checked the decision with that count: 1, then 16, 17 and 18 Phones, 2 minutes each. No RTX 2000 Ada could be placed that day, nor any other small Card under the Price limit, so it was played on an **RTX 4000 Ada, 20 GB, secure, $0.28/h**, with 13.6 cores.

| Phones | Speech to words: median / worst minute | Behind 1 Phone: median / worst minute | Waiting: first / last minute | Placed | Trip | CPU preparing | GPU | CPU busy | GPU busy, trips' stopwatch | GPU busy, Card's own count |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0.18 / 0.19 | +0.00 / +0.00 | 0.00 / 0.00 | 1 of 1 | 0.137 | 0.002 | 0.131 | 2% | 6% | 4% |
| 16 | 0.76 / 0.78 | +0.58 / +0.60 | 0.17 / 0.16 | 16 of 16 | 0.528 | 0.045 | 0.279 | 16% | 50% | 44% |
| 17 | 0.85 / 0.85 | +0.67 / +0.67 | 0.16 / 0.11 | 17 of 17 | 0.602 | 0.048 | 0.278 | 16% | 52% | 47% |
| 18 | 0.86 / 0.89 | +0.68 / +0.71 | 0.17 / 0.14 | 18 of 18 | 0.625 | 0.038 | 0.275 | 17% | 56% | 50% |

**Conclusion: the decision stands. This machine keeps up with 18 Phones, within 0.7 s of 1 Phone and its waiting not growing, with the CPU 17% busy; the Card's own count runs about 5 points below the trips' stopwatch, so the stopwatch's GPU busy shares above are slightly high but tell the same story.**

- With the GPU timed by its own marks, the CPU no longer waits for each step's work before preparing the next, so a copy to the GPU can wait there instead: the CPU preparing above includes that wait, and reading out shows as nothing. Together they are under a tenth of a trip, the most that overlap could save.
- On the RTX 2000 Ada the stopwatch read the GPU 93–97% busy where it fell behind; by this run's gap the Card's own count would have been about 90%, still no idle time for overlap to fill.
- The rental ran about 40 minutes with the wait for a Card to be placed, about **$0.19**; a first Card placed (an RTX A4000) never came up and was ended within that time. The GPU was ended and confirmed gone.
