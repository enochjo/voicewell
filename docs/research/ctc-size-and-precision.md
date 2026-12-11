# Which Omnilingual CTC size and precision to record next, and what each costs

**Conclusion: record two new builds on the next Bench remake: the CTC 7B at half precision, and the CTC 1B at half precision. The 7B is now affordable: it needs a 24 GB Card, and RunPod's Secure Cards that hold it cost $0.50–0.89 an hour for the whole Card today (RTX 3090 $0.50, RTX PRO 4000 $0.57, L4 $0.69, RTX 4090 $0.89, all low stock; the 48 GB A40 $0.59 with high stock). That is under ADR 100's $1 even counting the whole Card, against $0.24 for today's 16 GB Card. But no published test shows it hearing meetings much better: on the only published meeting test (AMI, recorded on headset microphones, not far away) the CTC 7B gets 17.5% of words wrong, worse than Whisper and far behind NVIDIA's Parakeet, and Meta's own averages show little gain from 3B to 7B. The 1B is the speed candidate: it scored within 0.005 of the 3B on our clips and does about two thirds of the 3B's GPU work, which pays for hearing every 1.3 s instead of every 2 s at today's cost. Skip the 300M (far worse in every published test) and full precision (cost the 3B no words on the Bench). 8-bit costs about no words in the one published test (300M–3B), but it only saves memory, so it matters only to put the 7B back on a 16 GB Card, and is worth recording only if the 7B wins.**

Research for #517 (map #514), 5 December 2026. Nothing was rented or spent. Prices and stock are live reads from RunPod's catalog on 5 December 2026. Figures marked **[inferred]** are reasoning from sources, not measurements. Earlier notes this builds on are cited by letter:

- **[S]** `speech-model-size-by-language.md`: published scores by size, Meta's speed and memory table.
- **[L]** `larger-speech-models-on-one-gpu.md`: the 3B and 7B measured on rented GPUs.
- **[W]** `windows-and-speech-models.md`: the 1B and 3B, half and full precision, scored on the Bench.
- **[F]** `a-full-table-on-the-smallest-card.md`: today's 3B with 8 Phones on the RTX 2000 Ada.
- **[G]** `where-lost-words-go.md`: which lost words are the speech model's.

Words used below:

- **Precision** is how many digits each of the model's numbers keeps. **Full** (32-bit) is how Meta publishes it; **half** (16-bit) is what Voicewell runs today; **8-bit** ("int8") and **4-bit** squeeze the numbers further. Less precision means less memory, and sometimes a little less accuracy.
- **Words wrong (WER)** is the share of words a model gets wrong; lower is better.
- **Far-field** means a microphone across the table, as a Phone is, not a headset at the mouth.

## 1. What a bigger model could win at all

The speech model is responsible for about **26 of the 41 words in 100 lost** in the Typical table: 8 where no Phone heard anything, 18 heard as something else on every Phone, plus about 18 garbled extra words in 100 **[G]**. That is the most a better speech model could win back. The rest is the pipeline (crediting, Overheard copies), which no model size changes.

## 2. Published accuracy by size on conversational and far-field English

**No published test scores the CTC sizes on far-field conversational English.** What exists:

| Test | 300M | 1B | 3B | 7B | Source |
|---|---|---|---|---|---|
| Open ASR Leaderboard, AMI meetings (headset mics), WER | not listed | not listed | not listed | **17.46** | [1] |
| Open ASR Leaderboard, English average of 9 sets, WER | not listed | not listed | not listed | 13.28 (last of 77) | [1] |
| Same board, private conversational sets, WER | not listed | not listed | not listed | 20.76 | [1] |
| FLEURS English (read speech), first 10 sentences, WER | 15.7 | 11.6 | 9.7 | none | [2] |
| Meta, FLEURS average of 81 languages, CER | 11.8 | 8.6 | 7.8 | 7.3 | [3, Table 5] |
| Meta, Common Voice average of 76 languages, CER | 17.6 | 14.8 | 13.7 | 13.8 | [3, Table 5] |
| Voicewell Bench, English meeting clips (older scoring), at 4 s × 2 | not recorded | 0.415 | 0.410 | not recorded | **[W]** |

For comparison on the same AMI set [1]: Whisper large-v3 13.63, Omnilingual's LLM 7B 14.03, NVIDIA Canary 1B v2 13.03, Parakeet TDT 0.6B v3 9.42, Nemotron 3.5 streaming 0.6B 13.43. The leaderboard's AMI is the **individual headset** recordings, as its source benchmark states [4], so it is easier than what a Phone across the table hears.

Meta's paper tests noise only on the 7B: the CTC 7B kept under 15% characters wrong for well-resourced languages even in the noisiest 1–5% of its test audio, and was otherwise flat across noise levels [3, section 5.7.3]. It reports no conversational or far-field result, and no noise result for the smaller sizes.

**Reading [inferred]:** the gain from 3B to 7B is small on read speech, nil on Common Voice, and the 7B is the weakest model on the leaderboard's meeting set. On our clips the 3B already did no better than the 1B **[W]**. A 7B win on our far-field clips is possible but unsupported by any source; only the Bench can tell, and since the Quick look has 3 clips a Scenario, a move of a few points will read as a tie.

## 3. Does 8-bit or 4-bit cost words?

The only published test of Omnilingual CTC at lower precision is a community conversion of the 300M, 1B and 3B v2 [2]: weight-only quantization (only the model's stored numbers are squeezed; the arithmetic stays 16-bit), 8-bit per output channel, 4-bit in groups of 128, on the first 10 FLEURS sentences per language. English WER:

| Size | 16-bit (bf16) | 8-bit | 4-bit | File size 16 / 8 / 4-bit |
|---|---|---|---|---|
| 300M | 15.7 | 15.7 | 17.4 | 0.65 / 0.34 / 0.19 GB |
| 1B | 11.6 | 11.6 | 12.1 | 1.95 / 0.99 / 0.55 GB |
| 3B | 9.7 | 9.7 | 9.0 | 6.16 / 3.12 / 1.70 GB |

Across its 24 languages the author finds "int8 matches bf16 within noise at half the memory" and 4-bit "costs a little accuracy, most on 300M" [2]. No 7B was converted, and no speed was measured. Voicewell's own check agrees in spirit: half against full precision changed the 3B's Bench scores by at most 0.002 **[W]**.

What 8-bit would buy Voicewell **[inferred]**: memory only. The 3B at half precision already fits today's 16 GB Card with a full Shared trip **[L, section 13]**, so 8-bit gains nothing there. For the 7B, 8-bit would shrink its stored numbers from about 13 GB to about 6.5 GB, likely putting it back on a 16 GB Card. Weight-only 8-bit is usually no faster, and can be slower, when many windows are heard in one batch, as a Shared trip does; and Voicewell would have to make and pin its own 8-bit copy, a packaging step ADR 167 rejected for now. So it is worth recording only after the 7B at half precision shows a win.

## 4. Which RunPod Cards hold the 7B at half precision

The 7B at half precision peaked at 13.9–14.3 GiB with one Phone **[L]**; it ran out of memory at full precision on a 24 GB Card **[L]**. A Shared trip of 20 Phone beats at 4 s windows added about 1 GiB to the 3B **[L, section 13]**; **[inferred]** the 7B's larger layers should add roughly twice that, so about 16–17 GiB in all: a **24 GB Card**, not the 16 GB one sessions rent today. Sessions run only on Secure Cards (ADR 130, 132).

Secure Cards with at least 24 GB and in stock, from RunPod's catalog with stock, 5 December 2026 (`list-gpu-types`, Pods, Secure; `get-capacity`):

| Card | Memory | Secure price an hour | Stock now |
|---|---|---|---|
| RTX 3090 | 24 GB | $0.50 | Low (EU-CZ-1) |
| RTX PRO 4000 Blackwell | 24 GB | $0.57 | Low (EU-RO-1) |
| A40 | 48 GB | $0.59 | **High** (EU-SE-1 high, CA-MTL-1 medium) |
| L4 | 24 GB | $0.69 | Low |
| RTX PRO 6000 MIG 24 GB (a slice of a larger GPU) | 24 GB | $0.69 | Low |
| RTX A6000 | 48 GB | $0.69 | Low (EU-SE-1) |
| RTX PRO 4500 Blackwell | 32 GB | $0.72 | Medium |
| RTX 4090 | 24 GB | $0.89 | Low |
| RTX A5000 | 24 GB | $0.27 | **none free** |

For comparison, today's Card, the 16 GB **RTX 2000 Ada, is $0.24** Secure, low stock (EU-RO-1, EUR-IS-1). The 24 GB RTX A5000 at $0.27 would be the cheap 7B Card but has none free today.

**Start time.** A 24 GB Card starts like any other; the 7B adds its 25 GiB download [S] and its load, 19 s on an RTX 4090 but 61–95 s on an RTX PRO 4500 **[L]**. The 3B's 12 GB downloaded inside the 24 s the models already took on one machine (`gpu-start-times.md`); **[inferred]** the 7B's 25 GB at the same ~500 MB/s would add about 25 s more, so a start roughly 30 s to 1.5 minutes slower than today's.

## 5. Room cost against ADR 100's $1 an hour

The Bench prices a room as the Card's price times the share of the GPU ten Phones keep busy. Today's 3B measures **$0.13–0.19 an hour** for 10 Phones (ADR 120). Today's 3B needs 0.063 GPU seconds per Phone second on the RTX 2000 Ada, so 10 Phones keep that Card about 63% busy **[F]**.

What each build would cost, **[inferred]** from Meta's relative speeds (A100, one clip at a time: 300M 0.001, 1B 0.002, 3B 0.003, 7B 0.006 seconds of work per second of audio [S]) and assuming the speech model is most of a trip's GPU time (the Diarizer's share is not measured):

| Build | GPU work against today's 3B | Card | Whole Card an hour | Bench-style room cost, 10 Phones |
|---|---|---|---|---|
| 300M half | about 1/3 | RTX 2000 Ada, 16 GB | $0.24 | about $0.05–0.07 |
| 1B half | about 2/3 | RTX 2000 Ada | $0.24 | about $0.09–0.13 |
| **3B half (today)** | 1 | RTX 2000 Ada | $0.24 | **$0.13–0.19 (measured)** |
| 7B half | about 2 | a 24 GB Card, $0.50–0.89 | $0.50–0.89 | about $0.25–0.40 on an RTX 3090 or 4090 (faster Cards than the 2000 Ada) |
| 7B 8-bit | about 2, maybe more | RTX 2000 Ada, if it fits | $0.24 | about $0.26–0.38, if it keeps up at all |

Every build is under $1 even counting the whole Card, so **the 7B no longer breaks the Cost limit**. Its real risk is keeping up: at about twice the 3B's work, 10 Phones on the RTX 2000 Ada would need about 2.3 s of GPU time every 2 s beat **[inferred]**, so the 7B must run on one of the faster 24 GB Cards, and the earlier ladder only reached 4 Phones on an RTX 4090 with older code **[L]**. A Phone ladder with the 7B on today's code would be needed before adopting it.

## 6. Speed numbers for hearing more often (#516)

How much GPU work hearing takes grows with how many times each moment is heard. Today a 4 s window is heard twice, a beat every 2 s. Keeping the 4 s window **[inferred]**:

| Beat | Times heard | 300M | 1B | 3B | 7B |
|---|---|---|---|---|---|
| 2 s (today) | 2 | 0.33× | 0.67× | **1×** | 2× |
| 1.33 s | 3 | 0.5× | **1×** | 1.5× | 3× |
| 1 s | 4 | 0.67× | 1.33× | 2× | 4× |
| 0.5 s | 8 | 1.33× | 2.67× | 4× | 8× |

Multiples of today's GPU work for the speech model. At today's 63% busy for 10 Phones **[F]**, up to about 1.5× would just about fit the RTX 2000 Ada (about 95% busy); more needs a faster Card, which the $1 leaves room for. So at today's cost the 1B could hear every 1.33 s, and the 300M every 1 s. The Bench's fast setting (1.92 s window, every 0.32 s) doubled the words wrong, though that is mostly its shorter window (ADR 120). Whether a sooner beat actually brings First shown under 1 s is #516's question.

## 7. What the next Bench remake should record

| Build | Record? | Why |
|---|---|---|
| **7B, half** | **Yes** | The only size with any chance of more right words; now affordable. Record on an A40 (48 GB, $0.59, high stock), under the Bench's $1 Price limit. |
| **1B, half** | **Yes** | Scored like the 3B on our clips **[W]** and costs about 2/3 the GPU work: the build that could pay for a sooner beat. Its old Recorded hearings predate today's code. |
| 3B, half | Already today's | The baseline. |
| 300M, half | No | Far worse in every published test (English FLEURS 15.7 against 9.7; Meta's averages 11.8 against 7.8). |
| Any size at full precision | No | Cost the 3B no words on the Bench **[W]**; double the memory. |
| 7B, 8-bit | Only if the 7B half wins | Would move the 7B back to a 16 GB Card; needs our own 8-bit copy, and its speed is unknown. |
| 3B or 1B, 8-bit | No | They already fit today's Card; 8-bit saves memory nobody needs. |

**[inferred]** Recording two more builds on the Quick look's clips adds only cents: one 120 s, 8-Phone clip cost about $0.01 to remake with the 3B **[F]**, and the 7B does about twice the work on a Card about twice the price. Recording another build is a code change, not a setting (ADR 167), so the remake ticket must let the Bench record builds besides today's.

## Gaps

- **No far-field or conversational score by CTC size anywhere.** The leaderboard lists only the 7B for English, on headset audio.
- **The 7B's speed and memory on today's code are unmeasured**, as is the Diarizer's share of a trip's GPU time, which sets how far a smaller model really saves.
- **No 7B 8-bit has been made or tested** by anyone found.

## Sources

1. Open ASR Leaderboard, Hugging Face, version 1.18.0 of 4 December 2026, English short-form, multilingual and scripted/conversational tables, read from the live Space's data on 5 December 2026. https://huggingface.co/spaces/hf-audio/open_asr_leaderboard
2. gabrione/omniasr-ctc-v2-safetensors, Hugging Face model card: bf16, int8 and int4 weight-only conversions of the CTC 300M, 1B and 3B v2, FLEURS first 10 test sentences per language and Waxal, with the author's notes on quantization. https://huggingface.co/gabrione/omniasr-ctc-v2-safetensors
3. Omnilingual ASR Team (Meta). "Omnilingual ASR: Open-Source Multilingual Speech Recognition for 1600+ Languages." arXiv 2511.09690v1 (Table 5; section 5.7.3, robustness to background noise). https://arxiv.org/abs/2511.09690
4. Gandhi, von Platen, Rush. "ESB: A Benchmark for Multi-Domain End-to-End Speech Recognition." arXiv 2210.13352 ("We use the individual headset microphones (AMI-IHM)"); the leaderboard's English sets come from it. https://arxiv.org/abs/2210.13352
5. RunPod catalog, read 5 December 2026: `list-gpu-types` (Pods, Secure, with availability) and `get-capacity`.
