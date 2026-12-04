# Translating speech that is still unfolding and correcting itself

Research done on 2026-12-04 from papers, shared-task reports, engineering write-ups and vendor pages. The question (issue #453): when the English transcript is still growing and rewriting its last few words, how do published systems translate it as it goes? What delay, rewrite rate and quality do they report, and what do they say about translating into Korean, whose word order differs from English? Anything a source does not say directly is marked **[inferred]**. "Not found" means I looked and found no first-party statement.

This note does not repeat `changing-text-already-shown.md`. That note covers Google Translate's masking-and-biasing result (rewrites cut from about 2.1 to 0.1 erased words per final word, quality almost unchanged, about 4.1 s delay), the 0.2 "low rewrite" line, and what readers say about flicker. It is referred to below as **the earlier note**.

A few words used below:

- **Re-translation**: translate the whole current sentence again every time the transcript changes, and replace what is shown.
- **Append-only** (researchers say "streaming" or "simultaneous"): once a translated word is shown it never changes; the system only decides *when* to add more.
- **Wait-k**: an append-only rule. Wait until the speaker is k words ahead, then add one translated word per new spoken word.
- **Local agreement**: an append-only rule. Translate the current text twice in a row (or with several guesses); show only the start that the guesses agree on.
- **Masking**: hide the last few translated words, which are the most likely to change.
- **Biasing**: when re-translating, nudge the model to keep the words already shown.
- **Normalized erasure (NE)**: shown words later taken back, per word in the final text. Voicewell's limit is under 0.2.
- **Lag** (papers say AL, LAAL or StreamLAAL): roughly, how many seconds after a word is spoken its translation appears. "Computation-aware" lag also counts the time the computer spends thinking; plain lag pretends the computer is instant.
- **BLEU, COMET**: automatic quality scores that compare a translation with a reference translation. BLEU counts shared words (0–100); COMET uses a neural model and tracks human judgement better (roughly 0–1). Scores are only comparable within one test.
- **SOV**: subject-object-verb word order (Korean, Japanese; German in some clauses). English is SVO, so an English verb that comes early must often go at the end of the Korean sentence.

## The short answer

1. **Two families, and they trade the same things differently.** Re-translation shows a guess at once and rewrites it; append-only methods (wait-k, local agreement, translate-at-pause) never rewrite but show words later. Google's 2020 comparison found re-translation "as good or better than" append-only systems once rewrites are held under 0.2 NE [1]. Meta found the opposite cost picture on its own cascade: plain re-translation flickered on 19–24% of characters versus 0–4% for an append-only decoder, and used more computer time [6].
2. **Raw re-translation with an LLM rewrites far too much for Voicewell's limit.** Zoom's 2025 study re-translated live Azure transcripts with small open LLMs: NE was 2.2–3.1 on real talks, and highest for Japanese (2.9–3.1) [5]. Reusing the previous translation as a draft (a form of biasing) cut that by about a quarter and sped decoding up 1.3–1.7 times; hiding the last 5 words on screen brought English→Chinese down to 0.35 with no quality loss [5]. Only Google's masking plus biasing reports getting under 0.2 (0.1) [earlier note].
3. **Delays in seconds.** In the 2025 international shared task (IWSLT), English→German systems ran at about 1.5–3.7 s lag, and the organisers gave English→Japanese a looser band: under 3.5 s counted as "low", 3.5–5 s as "high", against 2 s and 4 s for German [13]. The best English→Japanese system (Whisper plus a translation-tuned LLM, local agreement) lagged 4.2 s; the only low-latency one lagged 2.8 s with clearly lower quality (COMET 0.787 vs 0.841) [13]. Counting computing time added 0.3–1.4 s for most systems where it was measured (3.8 s for one slow baseline) [13]. Google's Gemini Live Translate (June 2026) says only that it stays "a few seconds behind the speaker" [16].
4. **Prompting an LLM works, and context helps a lot.** Every 2025 shared-task entry but one used an LLM [13]. A zero-shot (no extra training) prompt to Llama-3-70B, feeding it the partial English and its own partial translation, beat dedicated systems on English→German TED talks at about 1.4 s lag (AL) [11]. Adding a short topic and names summary to the prompt raised English→German BLEU from 31.1 to 36.8 [11]. A small 8-billion-parameter model did clearly worse [11]. Fine-tuned LLMs beat older dedicated models but are slower to compute [9].
5. **Korean specifically: very little published.** I found no paper or vendor page reporting English→Korean live translation with both delay and rewrite numbers. What exists: Samsung researchers call Korean and Japanese "rigid head-final languages" with low word-order match to English; their English→Korean wait-k scores were low (BLEU 10.9 at k=4 rising to 13.4 at k=12) and reordering the training data helped only a little [8]. Japanese, the nearest well-studied case, needs more delay [13] and rewrites more under re-translation [5]. A study of English→Korean human interpreters reports they lag about 3 s and tend to wait for the verb [30].
6. **Judging live translation against a finished-text translation is the standard method, with one known bias.** Shared tasks score live output against full-sentence translations, and on English→German those scores correlate well with people's live ratings (COMET about 0.73–0.80) [23][13]. But for English→Japanese, comparing with a normal (reordered) translation underrates good live translations that keep English order; Japanese researchers built "Simul-COMET" to correct this [24][25]. **[inferred]** The same bias should apply to Korean.
7. **LLM judges and LLM references are credible but not neutral.** Reference-free scoring by GPT-4 (GEMBA) and fine-tuned metrics were among the best at matching expert judgements in 2023–2024 shared tasks [26][27]. LLM translations now beat human references on automatic metrics in all 55 languages of one benchmark, including Korean, though the authors warn the metrics are untested in most of them [28]. LLMs rate their own writing higher than others' [29], which matters if the same model family both translates and judges.

## 1. The approaches, one by one

### Re-translating the tail on every change

- **How it works.** Every time the source changes, translate the whole current sentence again and replace the display. It is the natural fit for a transcript that itself rewrites, because any translation model can be used unchanged. [1]
- **Google, 2020.** On English→French and German→English, re-translation held under 0.2 NE matched or beat the best append-only systems of the time; held at 0 NE (full biasing) it still beat wait-k "at almost all latency levels". Lag was measured in words, not seconds. Its main cost is computing: work grows with the number of re-translations per sentence. [1]
- **Zoom, 2025 (Zeng et al., "Self-Speculative Biased Decoding").** The closest published match to Voicewell's set-up: English transcripts from Azure's live recogniser, translated by small off-the-shelf LLMs (Tower+ 2B and Qwen3-4B), into German, Chinese and Japanese. [5]
  - Plain re-translation NE on real talks (ACL 60/60): German 2.2–2.5, Chinese 2.2–2.3, Japanese 2.9–3.1. On clean text with a fixed 3-word lag: German 1.2–1.3, Japanese 2.0–2.1.
  - Their fix reuses the previous translation as a draft, checks it in one pass, and only regenerates from the first word that no longer fits. NE fell to 1.8–2.5 on real talks, quality was unchanged (COMET within 0.002), and decoding ran 1.3–1.7 times faster. Japanese gained least.
  - Hiding the last 3 or 5 words on screen (English→Chinese, clean text) took NE from 1.01 to 0.53 and 0.35, again with no quality loss.
- **Meta, 2024 (Rabatin, Seide, Chang).** English→Spanish cascade on an internal set. Repeated re-translation changed 19–20% of characters shown (23–24% on long sentences) versus 3.7% for an append-only beam decoder, lagged more (6.1 vs 4.8 words) and used about 38% more CPU per update. [6]
- **Self-training (Sen et al., EACL 2023).** Training the translation model on its own outputs made re-translation flicker less at the same lag and quality, by making translations follow source order more closely. Combining it with biasing helped further. [4]

### Waiting for a set number of words (wait-k)

- **How it works.** Start after k source words; then one target word per source word. Append-only, so NE is 0 by construction. [7]
- **Results.** The original paper (Baidu, 2019) reported "low latency and reasonable quality" on Chinese↔English and German↔English, with the model learning to guess words not yet spoken (for example a verb). [7] Google found a wait-k-style system trained on sentence beginnings "an extremely strong baseline" [1].
- **Korean.** Samsung researchers (Han et al., WMT 2021) trained wait-k English→Korean on 3.4 million sentence pairs and tested on TED talks. BLEU was 10.9 (k=4), 12.1 (k=6), 12.6 (k=8), 12.8 (k=10), 13.4 (k=12). Rewriting training translations to follow English order more closely added at most about 1 BLEU point. They describe English→Korean and English→Japanese as the least order-matched of five pairs, and say guessing ahead "would pose difficulty even to professional translators". [8]
- **[inferred]** At a typical speaking pace of about 2–3 words a second, k=4 to 12 means waiting roughly 1.5–5 s before the first Korean word, and guessing a Korean sentence-final verb before it is spoken risks a wrong guess that can never be taken back.

### Translating only at pauses or sentence ends

- **How it works.** Wait for the recogniser to mark a sentence or pause as final, then translate that whole piece once. No rewrites; quality as good as offline for that piece; delay grows with sentence length.
- **Evidence.** I found no recent paper that tests pure translate-at-sentence-end against the methods above. The nearest is the shared-task baseline that cuts audio at pauses (and then still uses local agreement inside each piece): for English→Japanese it scored COMET 0.591–0.667 at 2.2–3.5 s lag, far below the LLM-based systems, though it also used a much weaker translation model [13]. Azure's speech translation gives draft ("recognizing") translations that update and a final translation per utterance; its documentation says draft translations are not available in multi-language mode [18][19]. **[inferred]** Most meeting-caption products expose this "draft then final per utterance" pattern rather than true word-by-word translation.
- **Delay.** I found no paper giving end-of-sentence-only translation delay in seconds for meetings. **[inferred]** It is at least the sentence length plus the time for the recogniser to finalise plus one translation call, so several seconds per sentence and more for long ones. The earlier note records a large 2026 study finding that 7–12 s caption delays clearly hurt viewers.

### Masking the last words

- Google: hiding the unstable end was half of the 2.1 → 0.1 result [earlier note][2].
- Yao and Haddow (2020): a mask whose length adapts to how much the model's guesses disagree beats a fixed one. Example points on English→German: no-wait greedy settings gave NE 3.83 at lag 1.5 words; a larger adaptive mask gave NE 0.22 at lag 11.2 words. [3]
- Zoom (2025): hiding the last 5 words on screen only (the model still sees them) gave NE 0.35 for English→Chinese, with no quality or speed cost. [5]

### Biasing toward what was already shown

- Google (2020): a single weight from 0 (ignore what was shown) to 1 (never change it). At 1, NE is exactly 0 and the system becomes append-only. [1]
- Zoom (2025): the LLM version, with weight 0.2 in the main results; same quality, faster, fewer rewrites. [5]
- Local agreement is a close cousin: show only what two consecutive translations agree on. It is what the shared-task baselines and the 2025 winner (CUNI) used. [13][14] A relaxed version that commits a word when most of several guesses agree cut lag by about 40% for fine-tuned Llama 2 with a small quality gain (BLEU 31.0 → 31.3, nine European languages). [9]

### Prompting a large language model for live translation

- **Zero-shot prompting (Koshkin, Sudoh, Nakamura, 2024).** Llama-3-70B-Instruct, no extra training, temperature 0. Each step, the prompt holds an interpreter instruction, a topic-and-names summary, the English so far, and the model's own German so far as the start of its reply; the model either adds a word or signals "wait". With Whisper as the recogniser, English→German on TED: BLEU 22.1 at AL 1.36 s / LAAL 2.09 s, versus 19.8 for Meta's SeamlessStreaming at 1.44 / 1.78 s. Without the summary BLEU dropped about 5 points; without the reply-priming about 2. English→Spanish, French, Italian and Russian also tested; no Korean or Japanese. [11]
- **Fine-tuned LLM (Wang et al., 2023).** Llama-2-7B with light fine-tuning beat a dedicated translation model on quality (COMET 84.7 vs 81.0) at slightly lower lag, and held up much better on noisy recogniser output (Whisper-base, 17% word errors). It took more computing time per word. [9]
- **Conversation-style prompting (Wang et al., IWSLT 2025).** Laying out the live translation as a back-and-forth chat lets the model reuse its earlier work instead of recomputing, giving up to 2 times faster responses at similar quality. [10] Oregon State used it in the 2025 shared task. [13]
- **English→Japanese, 2026 (Zhang, Yang, Nakamura).** On ACL talks (text input, simulated timing), prompted and fine-tuned Qwen3-8B variants all landed at about 2.5–3.1 s lag with COMET 0.87–0.90. A step-by-step method in which the model chooses interpreter-like actions (drop filler, cut a sentence) did best: COMET 0.900 at 2.5 s. [12]
- **Shared task 2025.** All entries but one used an LLM. English→Japanese: CUNI (Whisper large plus EuroLLM, local agreement) BLEU 33.4, COMET 0.841 at 4.2 s; NAIST (Whisper plus Qwen2.5-7B) COMET 0.786–0.787 at 2.8–3.3 s; baselines 0.59–0.67 [13]. A professional Japanese interpreter marked 3 major errors in CUNI's output on two talks versus 20–21 major or critical errors for NAIST [13]. Czech→English: CUNI was rated close to a student interpreter and below a professional one, but about 3 times faster than either [13].

### Commercial products, where documented

| Product | What is documented | Delay | Korean |
|---|---|---|---|
| Google Translate live translate / Gemini 3.5 Live Translate | Translates continuously, "balancing the trade-off between waiting for context to improve quality and translating immediately"; 70+ languages; in Meet too [16][17] | "a few seconds behind the speaker" [16] | Supported; nothing Korean-specific said [16][17] |
| Google Translate Transcribe (2021) | Masking plus biasing | about 4.1 s | see earlier note |
| Microsoft Azure speech translation (behind Teams translated captions) | Draft translations update during an utterance; final per utterance; drafts not offered in multi-language mode [18]; adjustable "stable partial" threshold for the transcript trades flicker for delay [19] | not published | Supported language; no figures |
| Meta SeamlessStreaming (research model) | Append-only; 96 output text languages incl. Korean; English→other speech output 4.6 s behind on average; text quality 19.7 vs 22.2 BLEU offline [15] | text lag given in tokens; speech 4.6 s | Supported; no per-language number found |
| DeepL Voice for Meetings | Live translated captions in Teams, Zoom, Meet; Korean among spoken languages; transcription by Speechmatics [20] | not published | Supported |
| Apple Live Translation | Translated captions in FaceTime, spoken in calls; Korean announced for end of 2025 [21] | not published | Announced |
| Zoom translated captions | Zoom's own researchers published the re-translation study above [5]; a DeepL-paid study found Zoom's captions rewrote much more than DeepL's [22] | not published | not checked |

None of these vendors publishes a rewrite rate for its translated captions.

## 2. What the Korean (and Japanese) evidence says

- **Word order is the core problem.** Korean is verb-final. English→Korean has the lowest word-order match of the pairs Samsung tested, alongside English→Japanese. [8] Human English→Korean interpreters lag about 3 s and tend to wait for the verb (I saw this study's summary only, not the full paper). [30]
- **More delay is the accepted price.** The shared task allowed English→Japanese 3.5 s and 5 s where English→German got 2 s and 4 s. [13] **[inferred]** The organisers expected Japanese to need about 1–1.5 s more; Korean probably does too.
- **More rewrites under re-translation.** Japanese had the highest NE in Zoom's study (about 3 on real talks) and gained least from biasing. [5] **[inferred]** A Korean tail will change more than a German one, because the end of a Korean sentence depends on English words not yet spoken.
- **Quality scores can mislead.** Good live interpreting into Japanese keeps English order in chunks. Compared with a normal reordered translation, such output scores lower than it deserves. [24][25]
- **Not found:** any published English→Korean live translation result with an LLM, any English→Korean rewrite rate, or any product's Korean-specific delay.

## 3. Judging quality without human references

- **Live output against offline translations.** Researchers routinely do this. On English→German, offline scores correlated well with people's live ratings (Pearson 0.73–0.80 for COMET, lower for BLEU) and worked better against translations than against human interpreting; small test sets weaken this. [23] The 2025 shared task found human ratings "align well" with automatic ones for English→German and English→Japanese. [13]
- **The word-order bias.** For English→Japanese, offline references under-rate order-keeping live output; a COMET retrained on order-keeping translations (made by an LLM) matched interpreters' ratings better. [24][25]
- **LLM as judge with no reference.** GPT-4 prompted to score translations (GEMBA) reached about 90% agreement with experts on which system is better. It is reliable at system level and less at the level of single sentences. [27] In 2024, reference-free GPT-4 scoring shared second place with Google's best reference-free metric; it did very well for English→Spanish and Japanese→Chinese, less well for English→German. Fine-tuned metrics "continue to perform well" on LLM translations. [26]
- **LLM-made references.** LLM translations now top automatic metrics in all 55 language pairs of one benchmark, including English→Korean, but the authors warn metrics may be biased against human translation and are "largely untested" in most of those languages. [28] Human references in 2024 contained errors in 19–87% of segments. [31]
- **Self-preference.** GPT-4 and others rate their own writing above others' even when people judge it equal. [29] **[inferred]** If Claude makes both the live translation and the reference, or judges both, scores may be flattering; a different model family as reference or judge would reduce this.

## 4. What this suggests for Voicewell

Evidence, not a decision. Ranked by how well the evidence supports each option for "English transcript that rewrites its tail, Claude Haiku, Korean, NE under 0.2". All of this section is **[inferred]** from the sources above.

1. **Re-translate, but only the unsettled part, with masking and biasing.** Translate settled transcript lines once and leave them; for the unsettled tail, re-translate on each change, pass the previous Korean to the prompt as the reply to continue (biasing), and hide the last few Korean words or the unfinished clause (masking).
   - *Evidence:* the only published route to under 0.2 (Google, 0.1) [earlier note]; LLM versions shown to keep quality [5]. Masking alone got an LLM to 0.35 for Chinese [5], so for Korean both are likely needed.
   - *Delay:* first words almost at once; settled Korean perhaps 3–5 s behind, as in Google (4.1 s) and the Japanese shared-task results.
   - *Quality:* close to offline.
   - *Build:* moderate. Many API calls per sentence (cost grows with how often the tail changes); needs a mask rule and a "keep what you showed" prompt.
2. **Append-only with an LLM "keep or wait" rule (local agreement or zero-shot interpreter prompt).** Show a Korean word only once two successive Haiku outputs agree, or let Haiku decide to wait.
   - *Evidence:* the 2025 shared-task winner used local agreement [13]; zero-shot prompting matched dedicated systems [11].
   - *Rewrites:* near 0 from the translation side. But when the English transcript rewrites a word already translated, the Korean must still change, so NE is not 0.
   - *Delay:* about 3–4 s for Japanese in published results [12][13].
   - *Build:* moderate; two calls per update.
3. **Translate at pauses or sentence ends only.**
   - *Rewrites:* about 0 (only when the recogniser revises a finished line). *Quality:* best.
   - *Delay:* the worst, growing with sentence length; fails the "unfold as the transcript does" requirement unless paired with a draft.
   - *Build:* simplest; fewest API calls. A useful fallback, and a natural way to make the reference.
4. **Wait-k.** Weakest fit: built for models trained on sentence beginnings, which Haiku is not, and published English→Korean scores are low [8]. It would also force guessing the Korean verb with no way to take it back.

For the Bench: comparing the live final Korean with a whole-meeting LLM translation follows accepted practice [23], but expect it to under-rate correct live Korean that follows English order [24][25], and expect flattering scores if the same model family makes the reference [29]. Reporting COMET-style scores alongside an LLM judge, and spot-checking a few lines with a Korean reader, would show whether the bias matters.

## Sources

1. Arivazhagan et al., "Re-translation versus Streaming for Simultaneous Translation", IWSLT 2020. https://arxiv.org/abs/2004.03643
2. Arivazhagan and Cherry, "Stabilizing Live Speech Translation in Google Translate", Google Research blog, 2021. https://research.google/blog/stabilizing-live-speech-translation-in-google-translate/
3. Yao and Haddow, "Dynamic Masking for Improved Stability in Spoken Language Translation", AMTA 2020. https://arxiv.org/abs/2006.00249
4. Sen, Sennrich, Zhang and Haddow, "Self-training Reduces Flicker in Retranslation-based Simultaneous Translation", EACL 2023. https://aclanthology.org/2023.eacl-main.270
5. Zeng, Deng, Shu and Wang (Zoom Communications), "Self-Speculative Biased Decoding for Faster Re-Translation", arXiv 2509.21740, 2025–2026. https://arxiv.org/abs/2509.21740
6. Rabatin, Seide and Chang (Meta), "Navigating the Minefield of MT Beam Search in Cascaded Streaming Speech Translation", arXiv 2407.11010, 2024. https://arxiv.org/abs/2407.11010
7. Ma et al. (Baidu), "STACL: Simultaneous Translation with Implicit Anticipation and Controllable Latency using Prefix-to-Prefix Framework", ACL 2019. https://arxiv.org/abs/1810.08398
8. Han, Ahn, Choi, Chung, Kim and Cho (Samsung Research), "Monotonic Simultaneous Translation with Chunk-wise Reordering and Refinement", WMT 2021. https://arxiv.org/abs/2110.09646
9. Wang, Zhao, Vu, Shiri, Shareghi and Haffari, "Simultaneous Machine Translation with Large Language Models", 2023. https://arxiv.org/abs/2309.06706
10. Wang, Vu, Wang, Shareghi and Haffari, "Conversational SimulMT: Efficient Simultaneous Translation with Large Language Models", IWSLT 2025. https://arxiv.org/abs/2402.10552
11. Koshkin, Sudoh and Nakamura, "LLMs Are Zero-Shot Context-Aware Simultaneous Translators", 2024. https://arxiv.org/abs/2406.13476
12. Zhang, Yang and Nakamura, "Redefining Machine Simultaneous Interpretation: From Incremental Translation to Human-Like Strategies", arXiv 2601.11002, 2026. https://arxiv.org/abs/2601.11002
13. Agostinelli et al., "Findings of the IWSLT 2025 Evaluation Campaign", IWSLT 2025, section 4 and tables 18–20, 24–27. https://aclanthology.org/2025.iwslt-1.44
14. Macháček, Dabre and Bojar, "Turning Whisper into Real-Time Transcription System", IJCNLP-AACL 2023 demo (3.3 s transcript lag with local agreement). https://arxiv.org/abs/2307.14743
15. Seamless Communication (Meta), "Seamless: Multilingual Expressive and Streaming Speech Translation", 2023, SeamlessStreaming results. https://arxiv.org/abs/2312.05187
16. Google, "Fluid, natural voice translation with Gemini 3.5 Live Translate", 9 June 2026 (Korean version: https://blog.google/intl/ko-kr/company-news/technology/gemini-live-3-5-translate-kr/). https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-live-3-5-translate/
17. Google, "New AI-powered live translation and language learning tools in Google Translate", Aug 2025. https://blog.google/products/translate/language-learning-live-translate/
18. Microsoft Learn, "How to recognize and translate speech" (Azure Speech). https://learn.microsoft.com/en-us/azure/ai-services/speech-service/how-to-translate-speech
19. Microsoft Learn, "Captioning with speech to text" (stable partial result threshold). https://learn.microsoft.com/en-us/azure/ai-services/speech-service/captioning-concepts
20. DeepL, "DeepL Voice for Meetings" product page and launch press release. https://www.deepl.com/en/products/voice/deepl-voice-for-meetings and https://www.deepl.com/en/press-release/deepl-unveils-next-frontier-for-language-ai-with-voice-translation-solution-deepl-voice
21. Apple Newsroom, "New Apple Intelligence features are available today", Sep 2025. https://www.apple.com/newsroom/2025/09/new-apple-intelligence-features-are-available-today/
22. DeepL blog on the Slator caption-churn study (vendor-commissioned; also in the earlier note). https://www.deepl.com/pt-BR/blog/deepl-voice-slator-caption-churn
23. Macháček, Bojar and Dabre, "MT Metrics Correlate with Human Ratings of Simultaneous Speech Translation", IWSLT 2023. https://arxiv.org/abs/2211.08633
24. Doi, Ko, Makinae, Sudoh and Nakamura, "Word Order in English-Japanese Simultaneous Interpretation: Analyses and Evaluation using Chunk-wise Monotonic Translation", IWSLT 2024. https://arxiv.org/abs/2406.08940
25. Doi, Makinae, Sakai, Kamigaito and Watanabe, "Simul-COMET: A Quality Metric for Simultaneous Interpretation in Distant Language Pair Considering Word Order Difference", Findings of ACL 2026. https://aclanthology.org/2026.findings-acl.2110
26. Freitag et al., "Are LLMs Breaking MT Metrics? Results of the WMT24 Metrics Shared Task", WMT 2024. https://aclanthology.org/2024.wmt-1.2
27. Kocmi and Federmann, "Large Language Models Are State-of-the-Art Evaluators of Translation Quality", EAMT 2023. https://arxiv.org/abs/2302.14520
28. Deutsch et al., "WMT24++: Expanding the Language Coverage of WMT24 to 55 Languages & Dialects", Findings of ACL 2025. https://arxiv.org/abs/2502.12404
29. Panickssery, Bowman and Feng, "LLM Evaluators Recognize and Favor Their Own Generations", NeurIPS 2024. https://arxiv.org/abs/2404.13076
30. "Ear Voice Span in English into Korean Simultaneous Interpretation" (read via its ResearchGate summary only). https://www.researchgate.net/publication/272899217_Ear_Voice_Span_in_English_into_Korean_Simultaneous_Interpretation
31. Kim, Park and Kim, "REBEAL: Human References Are No Longer the Best Translation, and Metrics Do Not Notice", arXiv 2611.32623, 2026. https://arxiv.org/abs/2611.32623
