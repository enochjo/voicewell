# How much does a bigger speech model help in each of Voicewell's ten languages, and what does it cost?

Research done on 2026-11-30 for issue #237. The question: for English, Korean, Khmer, Mandarin, Russian, Ukrainian, Japanese, Arabic, Farsi and Spanish, how much more accurate is each size of Meta's Omnilingual ASR (300M, 1B, 3B, 7B; the plain "CTC" kind and the "LLM" kind) than the size below it? Do all sizes cover the same languages? Do other speech models beat Omnilingual on some of these languages and run live on a rented GPU? And where are these families heading?

Sources are Meta's paper, code repository and model cards; the Hugging Face model cards of every other model named; two public leaderboards (Hugging Face's Open ASR Leaderboard and the Open Universal Arabic ASR Leaderboard); and two benchmark write-ups that tested several Omnilingual sizes. Speeds and memory on Voicewell's own GPUs come from two earlier notes, cited as **[L]** (`larger-speech-models-on-one-gpu.md`) and **[W]** (`windows-and-speech-models.md`). Anything a source does not state directly is marked **[inferred]**. Where no figure is published, the tables say **none published**.

A few words used below:

- **Error rate.** The share of words (WER) or characters (CER) the model gets wrong, in percent. Lower is better: 5 means about 5 wrong in every 100. Chinese, Japanese, Korean and Khmer are usually scored by characters, since they don't put spaces between words.
- **CTC model.** The kind Voicewell uses today. It hears audio in one quick pass and gives a best guess for each moment. It writes lowercase with no punctuation and takes no hint about the language [4].
- **LLM model.** The same listening part with a small language model on top that writes the text out word piece by word piece. It is more accurate and much slower, and it can be told which language to expect [2][4].
- **v1 / v2.** Meta's first release (November 2025) and its improved December 2025 checkpoints [2]. Voicewell uses v2.
- **Test set.** The recordings a score was measured on. Scores on different test sets can't be compared with each other. FLEURS is read Wikipedia sentences; Common Voice is volunteers reading prompts; neither is a meeting.

## The short answer

1. **Every size covers exactly the same languages.** All eight v2 models list the same 1,648 language codes, and the four CTC sizes share the same 10,288-character alphabet [4]. All ten of Voicewell's languages are in, and Meta rates every one of them "high-resource" (more than 50 hours of training speech) [1, Table 25]. A bigger model does not add languages; it only hears the same ones better.
2. **Meta publishes no per-language results by size.** Its only per-language table is for the largest LLM model [3]. The paper gives averages over many languages by size [1, Table 5]. Every per-language, per-size figure below comes from someone else's test, and for most of Voicewell's languages there is no published 3B against 7B comparison at all.
3. **From 1B to 3B (CTC), every language that has been measured gets better, often a lot.** Spanish 5.6 to 4.5 [5]; Mandarin 15.4 to 11.3 [5]; Arabic on Common Voice 8.0 to 5.7 [6]; and on a tiny 10-sentence test, Korean 7.1 to 5.6, Japanese 15.1 to 7.3, Russian 12.8 to 8.9 [8]. According to **[L]** section 13, Voicewell's GPU listener already uses the CTC 3B, so this gain is already in hand.
4. **From 3B to 7B (CTC), the published gain is small or none.** Spanish 4.52 to 4.44 [5]. Mandarin 11.3 to 11.7, slightly *worse* [5]. Arabic: average error 37.8 to 38.1, slightly worse, though better on Common Voice (5.7 to 5.4) [6]. Meta's own averages: 7.8 to 7.3 on FLEURS, 13.7 to 13.8 on Common Voice [1, Table 5]. Nothing is published for 3B against 7B in Korean, Khmer, Russian, Ukrainian, Japanese or Farsi.
5. **The bigger step is CTC to LLM, not 3B to 7B.** At the same 7B size, the LLM model makes far fewer errors: Arabic 28.3 against 38.1 average [6]; Mandarin 6.2 against 11.7 [5]; English 9.5 against 13.3 [5]; Common Voice average 6.4 against 13.8 [1]. But it is about 15 times slower than the CTC 7B and 30 times slower than the CTC 3B in Meta's own timing [2], and its output does not fit the word-statistics decoder Voicewell planned **[inferred]** (section 4).
6. **What the 7B CTC costs on Voicewell's GPUs (measured).** About twice the memory of the 3B (13.9 against 7.2 GiB at half precision), fewer Phones on one GPU (2 against 3 on the same card), a slower start, and about 26 GB more to download **[L]**.
7. **Other families beat Omnilingual on some of these languages and can run live.** Qwen3-ASR-1.7B (Alibaba, free to use, has a streaming mode) is far better on Korean, Japanese and Mandarin [9]. NVIDIA's Parakeet v3 is small, very fast and strong on Russian, Ukrainian, Spanish and English [12]. NVIDIA's Nemotron 3.5 ASR and Mistral's Voxtral Realtime are built for live streaming [10][11]. **None of them covers Khmer**, and only Qwen3-ASR covers Farsi, poorly. For Khmer and Farsi, Omnilingual is the best open option found [7].
8. **Where things are heading.** Meta has changed nothing in its repository since 30 December 2025 and has announced no streaming version [16]. The other families are all moving to models built for live streaming, with language hints and punctuation built in [9][10][11].
9. **My reading [inferred]:** the published evidence does not justify moving from the CTC 3B to the CTC 7B for any of the ten languages. It does suggest two things worth testing on the Bench: Qwen3-ASR for Korean, Japanese and Mandarin, and keeping Omnilingual for Khmer and Farsi. No published test uses meeting speech in these languages, so only a Bench run with real clips in each language can settle it.

## 1. Do all sizes cover the same languages?

Yes.

- The Hugging Face cards of all eight v2 models (CTC and LLM at 300M, 1B, 3B and 7B) list the same 1,648 language codes. I compared the lists and they are identical [4].
- The four CTC v2 models all have a 10,288-entry alphabet [4]. The earlier note **[D]** checked that the 300M's alphabet matches the 3B's token for token.
- All ten Voicewell languages appear under these codes: `eng`, `kor`, `khm`, `cmn`, `rus`, `ukr`, `jpn`, `arb` (Standard Arabic), `fas` (Persian) and `spa` [4]. Farsi is listed as `fas_Arab`, not `pes` [1, Table 25][3].
- Meta's language table rates all ten as "H", high-resource, meaning more than 50 hours of training speech. Mandarin written in Traditional characters (`cmn_Hant`) is "M" [1, Table 25].
- One difference: the CTC models take no language hint; the LLM models accept one (for example `kor_Hang`), which "generally improves transcription quality" [4]. Meta found the hint mostly helps by stopping the model writing in the wrong language or script [1, section 5.8].

The models differ in **how well** they hear each language, not **which** languages they hear.

## 2. Per-language error rates by size

Lower is better. "None published" means I found no figure for that size and language. Each table names its test set; figures from different test sets must not be compared.

The sources, from strongest to weakest:

- **[5] Open ASR Leaderboard**, Hugging Face, version 1.17.0 of 26 November 2026. All eight v2 models, but only Mandarin and Spanish among Voicewell's languages in its multilingual part, plus English for the two 7B models only.
- **[6] Open Universal Arabic ASR Leaderboard.** All eight v1 models on six Arabic test sets covering many dialects.
- **[1] Meta's paper.** Averages over many languages by size, no single language.
- **[7] BuzzASR paper** (September 2026). Covers all ten languages, but only for "Omni 1B" and "Omni 7B". It does not say whether these are the CTC or the LLM models, or v1 or v2. Test set: Common Voice and FLEURS combined.
- **[8] A community test** on Hugging Face of the CTC v2 300M, 1B and 3B. It used only the **first 10 FLEURS sentences per language**, and its author warns to "read them as a comparison between sizes and precisions, not as benchmark scores".
- **[3] Meta's per-language table**: the LLM 7B only, test set not stated.

### Meta's averages across many languages (CER) [1, Table 5]

Test split; averages over the languages each set shares with Whisper.

| Model | FLEURS, 81 languages | Common Voice 22, 76 languages | Multilingual LibriSpeech, 8 languages |
|---|---|---|---|
| CTC 300M | 11.8 | 17.6 | 4.1 |
| CTC 1B | 8.6 | 14.8 | 3.1 |
| CTC 3B | 7.8 | 13.7 | 2.7 |
| CTC 7B | 7.3 | 13.8 | 2.5 |
| LLM 300M | 7.8 | 7.1 | 3.2 |
| LLM 1B | 6.6 | 6.5 | 2.7 |
| LLM 3B | 6.2 | 6.6 | 2.6 |
| LLM 7B | 5.6 | 6.4 | 2.4 |
| Whisper large-v3, for comparison | 22.6 | 55.6 | 2.0 |

These are v1 figures; the paper predates v2. The pattern: big gains up to 1B, smaller to 3B, little or none to 7B, and the LLM kind well ahead of CTC on Common Voice.

### English

| Model | Open ASR Leaderboard, English average WER [5] | FLEURS, first 10 sentences, WER [8] | Meta, LLM 7B, CER [3] |
|---|---|---|---|
| CTC 300M v2 | none published | 15.7 | |
| CTC 1B v2 | none published | 11.6 | |
| CTC 3B v2 | none published | 9.7 | |
| CTC 7B v2 | 13.28 | none published | |
| LLM 7B v2 | 9.51 | none published | 3.0 |

BuzzASR, Common Voice plus FLEURS, CER: Omni 1B 7.20, Omni 7B 5.55, Whisper large-v3 4.34 [7]. Voicewell's own Bench on English meeting clips found the CTC 3B and 1B within 0.005 of each other **[W]**.

### Korean

| Model | FLEURS, first 10 sentences, CER [8] | Common Voice + FLEURS, CER [7] |
|---|---|---|
| CTC 300M v2 | 9.9 | |
| CTC 1B v2 | 7.1 | |
| CTC 3B v2 | 5.6 | |
| CTC 7B | none published | |
| Omni 1B (kind not stated) | | 13.41 |
| Omni 7B (kind not stated) | | 11.19 |
| Whisper large-v3 | | 5.72 |

Meta's LLM 7B: 5.8 CER, test set not stated [3]. No 3B against 7B comparison is published.

### Khmer

| Model | Common Voice + FLEURS, CER [7] |
|---|---|
| Omni 1B (kind not stated) | 13.29 |
| Omni 7B (kind not stated) | 9.87 |
| Whisper large-v3 | 103.19 (unusable) |
| MMS 1B (Meta's older model) | 18.26 |

Meta's LLM 7B: 4.8 CER, test set not stated [3]. **No figure is published for the 300M or 3B**, and none for any CTC size by name.

### Mandarin Chinese

| Model | Open ASR Leaderboard, CER, FLEURS + AISHELL-1 [5] |
|---|---|
| CTC 300M v2 | 19.77 |
| CTC 1B v2 | 15.42 |
| CTC 3B v2 | 11.32 |
| CTC 7B v2 | 11.73 |
| LLM 300M v2 | 7.66 |
| LLM 1B v2 | 8.40 |
| LLM 3B v2 | 10.66 |
| LLM 7B v2 | 6.18 |
| Qwen3-ASR-1.7B | 2.12 |
| Whisper large-v3 | 4.78 |

The LLM sizes get worse from 300M to 3B, then better at 7B. **[inferred]** A likely cause is the model sometimes writing in the wrong script, which Meta reports inflates its error on FLEURS and Common Voice [1, sections 5.4 and 5.8]; the leaderboard does not say whether it passed a language hint. BuzzASR (Common Voice + FLEURS, CER): Omni 1B 32.40, Omni 7B 26.80, Whisper large-v3 15.31 [7]. Meta's LLM 7B: 11.5 CER [3].

### Russian

| Model | FLEURS, first 10 sentences, WER [8] | Common Voice + FLEURS, CER / WER [7] |
|---|---|---|
| CTC 300M v2 | 28.2 | |
| CTC 1B v2 | 12.8 | |
| CTC 3B v2 | 8.9 | |
| CTC 7B | none published | |
| Omni 1B (kind not stated) | | 5.62 / 19.01 |
| Omni 7B (kind not stated) | | 3.83 / 12.34 |
| Whisper large-v3 | | 2.78 / 7.91 |

Meta's LLM 7B: 1.5 CER [3]. No 3B against 7B comparison is published.

### Ukrainian

| Model | Common Voice + FLEURS, CER / WER [7] |
|---|---|
| Omni 1B (kind not stated) | 5.52 / 21.84 |
| Omni 7B (kind not stated) | 3.69 / 14.56 |
| Whisper large-v3 | 3.21 / 11.60 |

Meta's LLM 7B: 2.1 CER [3]. **No figure is published for the 300M or 3B.**

### Japanese

| Model | FLEURS, first 10 sentences, CER [8] | Common Voice + FLEURS, CER [7] |
|---|---|---|
| CTC 300M v2 | 21.7 | |
| CTC 1B v2 | 15.1 | |
| CTC 3B v2 | 7.3 | |
| CTC 7B | none published | |
| Omni 1B (kind not stated) | | 32.71 |
| Omni 7B (kind not stated) | | 28.24 |
| Whisper large-v3 | | 23.34 |

Meta's LLM 7B: 19.2 CER, the worst of the ten languages in Meta's own table, despite 935 hours of training speech [3]. Japanese is where Omnilingual is weakest.

### Arabic

All eight **v1** models on the Open Universal Arabic ASR Leaderboard [6]. "Average" is over six test sets: SADA (Saudi TV), Common Voice 18, MASC clean and noisy (YouTube), MGB-2 (Al Jazeera) and Casablanca (North African dialects).

| Model | Average WER | Average CER | Common Voice CER | MGB-2 CER |
|---|---|---|---|---|
| CTC 300M | 46.65 | 21.86 | 11.66 | 10.03 |
| CTC 1B | 39.29 | 20.47 | 7.97 | 8.56 |
| CTC 3B | 37.78 | 19.79 | 5.74 | 8.28 |
| CTC 7B | 38.12 | 20.91 | 5.36 | 9.78 |
| LLM 300M | 32.96 | 14.84 | 4.04 | 7.86 |
| LLM 1B | 29.96 | 13.40 | 2.97 | 7.56 |
| LLM 3B | 29.96 | 13.77 | 2.80 | 7.06 |
| LLM 7B | 28.32 | 12.52 | 2.71 | 7.10 |
| Cohere Transcribe Arabic (07-2026), best on the board | 24.19 | 11.46 | 1.56 | 8.38 |
| Qwen3-ASR-1.7B | 33.36 | 12.33 | 5.06 | 6.25 |
| Whisper large-v3 | 36.86 | 17.21 | 5.74 | 7.74 |

BuzzASR (Common Voice + FLEURS, CER): Omni 1B 13.83, Omni 7B 11.60 [7]. Meta's LLM 7B: 2.4 CER on Standard Arabic [3]. The dialect sets (SADA, Casablanca) are where every model struggles.

### Farsi (Persian)

| Model | Common Voice + FLEURS, CER / WER [7] |
|---|---|
| Omni 1B (kind not stated) | 9.22 / 28.45 |
| Omni 7B (kind not stated) | 7.04 / 22.02 |
| MMS 1B | 6.85 / 26.06 |
| Whisper large-v3 | 11.98 / 37.66 |

Meta's LLM 7B: 3.4 CER [3]. **No figure is published for the 300M or 3B.**

### Spanish

| Model | Open ASR Leaderboard, WER, FLEURS + Common Voice + MLS [5] |
|---|---|
| CTC 300M v2 | 9.97 |
| CTC 1B v2 | 5.61 |
| CTC 3B v2 | 4.52 |
| CTC 7B v2 | 4.44 |
| LLM 300M v2 | 5.74 |
| LLM 1B v2 | 4.18 |
| LLM 3B v2 | 3.85 |
| LLM 7B v2 | 3.38 |
| Cohere Transcribe | 2.81 |
| Whisper large-v3 | 3.35 |

The 10-sentence test gives 5.1, 0.3 and 0.0 WER for the CTC 300M, 1B and 3B [8]; with so few sentences that means only "few or no errors". Meta's LLM 7B: 1.3 CER [3].

### Summary: what is known about 3B against 7B, per language

| Language | Published 3B vs 7B comparison? | What it shows |
|---|---|---|
| English | No | 1B to 3B helps on read speech [8]; not on Voicewell's meetings **[W]** |
| Korean | No | 1B to 3B helps [8] |
| Khmer | No | 1B to 7B helps (13.3 to 9.9) [7]; 3B untested |
| Mandarin | Yes [5] | CTC: no gain (11.3 to 11.7) |
| Russian | No | 1B to 3B helps [8]; 1B to 7B helps [7] |
| Ukrainian | No | 1B to 7B helps (5.5 to 3.7 CER) [7]; 3B untested |
| Japanese | No | 1B to 3B helps a lot (15.1 to 7.3, 10 sentences) [8] |
| Arabic | Yes, v1 [6] | CTC: no gain on average (37.8 to 38.1) |
| Farsi | No | 1B to 7B helps (9.2 to 7.0) [7]; 3B untested |
| Spanish | Yes [5] | CTC: tiny gain (4.52 to 4.44) |

**[inferred]** Where BuzzASR shows a 1B-to-7B gain (Khmer, Ukrainian, Farsi, Russian), some of it is the 1B-to-3B step the other tests show, so the 3B-to-7B share is unknown and probably smaller.

## 3. What each size costs to run

### Meta's own figures [2]

On an A100, one 30-second clip at a time, half precision ("BF16"):

| Model | Download | GPU memory | Speed: seconds of work per second of audio | Relative speed |
|---|---|---|---|---|
| CTC 300M | 1.3 GiB | about 2 GiB | 0.001 | 96× the LLM 7B |
| CTC 1B | 3.7 GiB | about 3 GiB | 0.002 | 48× |
| CTC 3B | 12.0 GiB | about 8 GiB | 0.003 | 32× |
| CTC 7B | 25.0 GiB | about 15 GiB | 0.006 | 16× |
| LLM 300M | 6.1 GiB | about 5 GiB | 0.090 | about 1× |
| LLM 1B | 8.5 GiB | about 6 GiB | 0.091 | about 1× |
| LLM 3B | 17.0 GiB | about 10 GiB | 0.093 | about 1× |
| LLM 7B | 30.0 GiB | about 17 GiB | 0.092 | 1× |

All LLM sizes run at about the same speed, because writing the text out piece by piece takes most of the time, not the listening part **[inferred]**. Meta's tools accept only clips shorter than 40 seconds for the CTC and LLM models; separate "Unlimited" LLM versions handle long audio [2]. The Open ASR Leaderboard, which runs many clips at once, measured the CTC 7B at 580 times faster than real time and the LLM 7B at 145 times [5].

### Measured on Voicewell's own GPUs **[L]** **[W]**

| Model, half precision | Peak GPU memory | Phones kept up with on one GPU | Load time |
|---|---|---|---|
| CTC 1B | 3.2 GiB | about 3 (RTX PRO 4500, $0.72/h) | 14–16 s |
| CTC 3B | 7.2 GiB | 3 (RTX PRO 4500); 5 at the 4 s × 2 window with Shared trips (RTX A5000, $0.27/h) | 16–18 s |
| CTC 7B | 13.9 GiB | 2 (RTX PRO 4500); 4 (RTX 4090, $0.89/h) | 19–95 s |

At the Phone counts they kept up with, the 7B added at most 0.7 s of delay at the median **[L]**. The earlier note found the Phone limit is set partly by work around each Grid run, not only by the model's size **[L]** section 6.

### The LLM kind on Voicewell's GPUs **[inferred]**

None of these were measured. From Meta's timing, the LLM models do about 30 times the GPU work of the CTC 3B per second of audio [2]. With every Phone heard every 2 s, an LLM model would likely keep up with only one or two Phones per GPU, if any. Three more catches:

- It writes text, not the per-moment guesses the planned word-statistics decoder works from **[D]**, so that plan would not apply.
- Its text can change from one window to the next in ways a CTC model's does not, which matters for steady text.
- It needs 10 to 17 GiB, so it would take a 16 or 24 GB card [2].

## 4. Other families that beat Omnilingual on some languages

Which of Voicewell's ten languages each open model covers, from its own card or report:

| Family | En | Ko | Km | Zh | Ru | Uk | Ja | Ar | Fa | Es | Licence | Live streaming? |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Omnilingual ASR (Meta) [4] | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | Apache 2.0 | No; Voicewell cuts audio into windows itself |
| Qwen3-ASR 0.6B / 1.7B (Alibaba) [9] | ✓ | ✓ | – | ✓ | ✓ | – | ✓ | ✓ | ✓ | ✓ | Apache 2.0 | Yes, 2 s chunks |
| Nemotron 3.5 ASR streaming 0.6B (NVIDIA) [10] | ✓ | ✓ | – | ✓ (weaker tier) | ✓ | ✓ | ✓ | ✓ | – | ✓ | OpenMDW 1.1 | Yes, built for it |
| Voxtral Mini 4B Realtime (Mistral) [11] | ✓ | ✓ | – | ✓ | ✓ | – | ✓ | ✓ | – | ✓ | Apache 2.0 | Yes, built for it |
| Parakeet TDT 0.6B v3 (NVIDIA) [12] | ✓ | – | – | – | ✓ | ✓ | – | – | – | ✓ | CC BY 4.0 | No, but very fast |
| Canary 1B v2 (NVIDIA) [13] | ✓ | – | – | – | ✓ | ✓ | – | – | – | ✓ | CC BY 4.0 | No |
| Cohere Transcribe 03-2026, 2B [14] | ✓ | ✓ | – | ✓ | – | – | ✓ | ✓ | – | ✓ | Apache 2.0 (sign-up needed) | Not described |
| Whisper large-v3 (OpenAI) [7] | ✓ | ✓ | ✓ (unusable) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | MIT | No |

Only Omnilingual covers all ten well. **Khmer has no other usable open model** among these.

### Qwen3-ASR-1.7B: the strongest challenger for Korean, Japanese and Mandarin

Released January 2026 [9]. FLEURS test set, error in percent; CER for Korean and Mandarin, and per the report WER for word-spaced languages (the report does not say which it uses for Japanese) [9, Tables 8 and appendix]:

| Language | Qwen3-ASR-0.6B | Qwen3-ASR-1.7B | Same language, best Omnilingual figure found |
|---|---|---|---|
| English | 4.39 | 3.35 | (different test sets only) |
| Korean | 3.72 | 2.57 | 5.6, CTC 3B, 10 sentences [8] |
| Mandarin | 2.88 | 2.41 | 6.18, LLM 7B; 11.32, CTC 3B (FLEURS + AISHELL-1) [5] |
| Russian | 9.91 | 5.99 | 8.9, CTC 3B, 10 sentences [8] |
| Japanese | 8.33 | 5.20 | 7.3, CTC 3B, 10 sentences [8] |
| Arabic | 25.51 | 16.98 | worse than Omnilingual LLM on the Arabic board [6] |
| Farsi | 53.76 | 29.90 | Omnilingual better [7] |
| Spanish | 4.94 | 3.36 | 4.52, CTC 3B (Open ASR Leaderboard) [5] |

On the one test both appear in, Mandarin on the Open ASR Leaderboard, Qwen3-ASR-1.7B scores 2.12 against the CTC 3B's 11.32 [5]. Its streaming mode (2 s chunks) costs a little accuracy: FLEURS English 3.35 to 4.02, Mandarin 2.41 to 2.84 [9, Table 8]. It runs on vLLM; the 0.6B handled 32 clips at once with the first words out in 1.6 s at the 95th percentile [9, Table 2]. **[inferred]** At 1.7B it would need about 4 GB for its weights at half precision, less than the CTC 3B.

### Nemotron 3.5 ASR streaming 0.6B: cheapest true live streaming

Released 4 June 2026 [10]. It listens to each new slice once and keeps its memory of what came before, with slices from 80 ms to 1.12 s. On one H100, NVIDIA reports 240 streams at once at 80 ms and 2,400 at 1.12 s [10]. FLEURS, language given, 1.12 s slices (CER for Korean, Japanese, Mandarin) [10]:

| English | Korean | Mandarin | Russian | Ukrainian | Japanese | Arabic | Spanish |
|---|---|---|---|---|---|---|---|
| 7.91 | 7.12 | 19.28 | 9.17 | 13.07 | 11.48 | 12.03 | 4.11 |

Its accuracy looks no better than the Omnilingual CTC 3B where they can be compared roughly **[inferred]**, and it is weak on Mandarin. Its appeal is cost and built-in live streaming.

### Voxtral Mini 4B Realtime: live streaming with good European accuracy

Released February 2026 [11]. Delay can be set from 240 ms to 2.4 s; needs a GPU with at least 16 GB [11]. FLEURS at 480 ms delay: English 4.90, Korean 15.74, Mandarin 10.45, Russian 6.02, Japanese 9.59, Arabic 22.53, Spanish 3.31 [11]. Korean and Arabic are weak.

### Parakeet TDT 0.6B v3 and Canary 1B v2: Russian, Ukrainian, Spanish, English

FLEURS test, WER [12][13]:

| Model | English | Russian | Ukrainian | Spanish |
|---|---|---|---|---|
| Parakeet TDT 0.6B v3 | 4.85 | 5.51 | 6.79 | 3.45 |
| Canary 1B v2 | 4.50 | 6.90 | 10.50 | 2.90 |

Parakeet v3 ran at 6,322 times faster than real time on the Open ASR Leaderboard [5]. There is no same-test comparison with Omnilingual for Russian or Ukrainian. On BuzzASR's test, even Whisper large-v3 beat the Omni 7B on both [7], which suggests **[inferred]** Omnilingual is not the strongest choice for these two.

### Whisper large-v3

On BuzzASR's test, Whisper large-v3 beat the Omni 7B on English, Korean, Mandarin, Russian, Ukrainian, Japanese and Spanish, and lost on Khmer, Farsi and Arabic [7]. It is not built for live use and is slower than the CTC models [5].

## 5. Where the families are heading

- **Meta, Omnilingual.** v1 in November 2025; v2 checkpoints and "Unlimited" long-audio LLM models in December 2025; the per-language table on 30 December 2025. The repository has had no changes since [16][2]. Hugging Face published its own conversions of the v2 models on 13 November 2026 [4]. I found no announced streaming version or v3.
- **Alibaba, Qwen.** Qwen3-ASR open in January 2026, with streaming built in [9]. Its successors, Qwen-Audio-3.0-ASR and 3.1-ASR (September and October 2026), keep 30 languages and add "variants for asynchronous file transcription, low-latency streaming, interactive voice input" and speaker-labelled transcripts [15]. I did not confirm whether their weights are released.
- **NVIDIA.** Parakeet v3 and Canary v2 grew from English to 25 European languages [12][13]. Nemotron 3.5 ASR streaming (June 2026) adds Korean, Japanese, Arabic and Mandarin to a live streaming model [10]. A large 30B Nemotron 3.5 Transcribe now tops the Open ASR Leaderboard's multilingual table [5].
- **Mistral and Cohere.** Mistral released a live streaming model in February 2026 [11]. Cohere released a 14-language model in March 2026 and an Arabic version that now leads the Arabic board [14][6].
- **The common direction [inferred]:** models built for live streaming, given a language hint, writing punctuation, at 0.6B to 4B in size. They cover 13 to 50 languages, all of them big ones. None of the new families covers Khmer, and only Qwen covers Farsi.

## 6. Gaps in the evidence

- **Meta publishes no per-language results for any size but the LLM 7B**, and does not say which test set that table used or whether it is v1 or v2 [3].
- **No published 3B against 7B comparison** for Korean, Khmer, Russian, Ukrainian, Japanese or Farsi. For English, only the two 7B models are on the leaderboard.
- **Khmer, Ukrainian and Farsi** have only BuzzASR's 1B and 7B figures, with the model kind and version unstated [7].
- **The only Korean, Japanese and Russian figures by CTC size** come from 10 sentences per language [8].
- **Every test set is read or broadcast speech.** None is a meeting with overlapping talk and room noise, which is what Voicewell hears. Voicewell's own Bench found the 3B no better than the 1B on English meetings **[W]**.
- **Scores from different tests disagree.** For example, Meta's table gives the LLM 7B 2.4 CER on Arabic [3], while BuzzASR's Omni 7B gets 11.6 [7]. Only figures from the same test can be compared.
- **The LLM models' speed in Voicewell's setting is unmeasured**, and so is Qwen3-ASR's or Nemotron's on Voicewell's GPUs.

## Sources

1. Omnilingual ASR Team (Meta). "Omnilingual ASR: Open-Source Multilingual Speech Recognition for 1600+ Languages." arXiv 2511.09690v1, 12 November 2025. https://arxiv.org/abs/2511.09690 (Table 5: comparison with Whisper by size; section 5.4: script errors on FLEURS and Common Voice; section 5.8: language conditioning; Table 25: language list with resource levels.)
2. facebookresearch/omnilingual-asr, README: model table (sizes, memory, speed), "December 2025 Update", 40-second limit. https://github.com/facebookresearch/omnilingual-asr
3. Same repository, `per_language_results_table_7B_llm_asr.csv` (per-language CER and training hours, "obtained by 7B LLM ASR model", added 30 December 2025). https://github.com/facebookresearch/omnilingual-asr/blob/main/per_language_results_table_7B_llm_asr.csv
4. Hugging Face model cards and `config.json` of `hf-audio/omniasr-ctc-{300m,1b,3b,7b}-v2` and `hf-audio/omniasr-llm-{300m,1b,3b,7b}-v2` (language lists, alphabet size, language hints). https://huggingface.co/hf-audio/omniasr-ctc-7b-v2
5. Open ASR Leaderboard, Hugging Face, version 1.17.0, 26 November 2026 (English and multilingual tables, read from the live app). https://huggingface.co/spaces/hf-audio/open_asr_leaderboard. Test sets per language: https://github.com/huggingface/open_asr_leaderboard (README: "Chinese (Mandarin) is evaluated on FLEURS and AISHELL-1 and scored with CER"). Paper: Srivastav et al., arXiv 2510.06961v4. https://arxiv.org/abs/2510.06961
6. Open Universal Arabic ASR Leaderboard (Elm), results in the Space's `app.py`, latest update 25 November 2026. https://huggingface.co/spaces/elmresearchcenter/open_universal_arabic_asr_leaderboard. Changelog (Omnilingual models added 13 November 2025): https://github.com/Natural-Language-Processing-Elm/open_universal_arabic_asr_leaderboard. Paper: Wang et al., arXiv 2412.13788.
7. Singh, Yadavalli, Arnett, Warstadt. "BuzzASR: A Swarm of 100+ Monolingual Speech Recognition Models." arXiv 2609.09554v2, 4 October 2026, Tables 7 (CER) and 8 (WER). https://arxiv.org/abs/2609.09554
8. gabrione/omniasr-ctc-v2-safetensors, Hugging Face model card (first 10 FLEURS test sentences per language, greedy CTC). https://huggingface.co/gabrione/omniasr-ctc-v2-safetensors
9. Qwen Team. "Qwen3-ASR Technical Report." arXiv 2601.21337, January 2026 (Table 1 languages, Table 2 speed, Table 5 averages, Table 8 streaming, appendix per-language FLEURS). https://arxiv.org/abs/2601.21337. Model card: https://huggingface.co/Qwen/Qwen3-ASR-1.7B
10. NVIDIA. `nvidia/nemotron-3.5-asr-streaming-0.6b` model card (release 4 June 2026, languages, FLEURS by slice size, H100 streams). https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b
11. Mistral AI. `mistralai/Voxtral-Mini-4B-Realtime-2602` model card. https://huggingface.co/mistralai/Voxtral-Mini-4B-Realtime-2602
12. NVIDIA. `nvidia/parakeet-tdt-0.6b-v3` model card (FLEURS per language). https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3
13. NVIDIA. `nvidia/canary-1b-v2` model card (FLEURS per language). https://huggingface.co/nvidia/canary-1b-v2
14. Cohere Labs. `CohereLabs/cohere-transcribe-03-2026` model card and Hugging Face metadata (14 languages, Apache 2.0, gated, about 2.07 billion parameters, created 24 March 2026). https://huggingface.co/CohereLabs/cohere-transcribe-03-2026
15. Qwen Team. "Qwen-Audio-3.1-ASR Technical Report." arXiv 2610.28711, 20 October 2026 (abstract). https://arxiv.org/abs/2610.28711
16. facebookresearch/omnilingual-asr commit and release history, read 30 November 2026 (last commit 30 December 2025; releases 0.1.0 on 12 December 2025 and 0.2.0 on 22 December 2025). https://github.com/facebookresearch/omnilingual-asr/commits/main

**[L]** `docs/research/larger-speech-models-on-one-gpu.md`. **[W]** `docs/research/windows-and-speech-models.md`. **[D]** `docs/research/word-statistics-decoder-facts.md`.
