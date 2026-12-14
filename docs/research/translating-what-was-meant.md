# Can an LLM translate what was meant from misheard speech, and how often does it fix what was right?

Research done on 2026-12-12 for issue #759, part of map #756, from papers and their own tables. The question: when an LLM such as Haiku translates speech-recogniser output with mistakes in it, can it translate what the speaker meant rather than what was misheard, how much does that recover at an error rate like Voicewell's, how often does it "fix" words that were right, and what keeps it honest? Anything a source does not say directly is marked **[inferred]**. "Not found" means I looked and found no first-party statement.

This note does not repeat `translating-unfolding-speech.md` (when and how to translate as speech unfolds) or `changing-text-already-shown.md` (how products and readers handle text that changes, including Google's finding that colouring words by confidence distracts readers).

A few words used below:

- **WER / CER**: share of words (or characters) wrong against what was really said. Lower is better.
- **Error correction** (papers say "generative error correction", GER): an LLM rewrites the recogniser's text into what it thinks was said.
- **N-best list**: the recogniser's top few guesses at a whole sentence, not just its best one. A **lattice** or **confusion network** keeps, for each place in the sentence, every word the recogniser considered with its chance. Voicewell's word scorer already keeps something close to this: each **spot** has its **candidates** with a chance each (`GLOSSARY.md`).
- **Oracle**: the best that could be picked from the alternatives if you knew the answer. It bounds what choosing among them can win.
- **Zero-shot / few-shot / fine-tuned**: the LLM is only told what to do; is also shown a few worked examples; or is trained on thousands of examples. Haiku today is zero-shot.
- **Repair / damage**: a wrong word the LLM made right; a right word the LLM made wrong.
- **BLEU, COMET, chrF**: automatic translation scores against a reference translation. Scores compare only within one test.

## Where Voicewell starts

From the translated Quick look on `worktree-issue-727-reader-in-translated` (`bench/runs/2026-12-12-020348-worktree-issue-727-reader-in-translated/summary.md`), Typical table:

- 40.9% of words wrong whoever said them; per 100 words said, **42.0 missed**, 10.9 extra and only **4.9 misheard** (counted under the right person). "…" gaps count as missed.
- **[inferred]** Since a word under the wrong person or shown too late counts as one missed plus one extra, and there are only 10.9 extra, at least about 31 of every 100 words said have no shown word standing for them at all. Voicewell's hearing mostly loses words; it rarely shows a wrong one.
- Drowned-word guesses, made by Haiku from each spot's candidates and chances plus the conversation, and marked in brackets: **74.3% of guesses right**, 0.5 wrong guesses per 100 words said.
- Translation closeness (chrF against Opus's Korean of the true words): 17.3 for the whole system, 29.7 for the true words translated live, 36.5 all at once. Hearing loses 12.3 points.

## The short answer

1. **Yes, LLMs can translate or transcribe nearer what was meant, but the gain is modest and needs alternatives, examples or training.** Prompted with only the best guess, ChatGPT made recognition *worse* (6.90% → 8.25% WER) through "many unnecessary changes" [2]. Given a 5-best list it helped (6.90 → 6.64) [2]. Few-shot GPT-3.5 with 5-best lists cut WER on noisy and accented speech by about 15% of its errors (CHiME-4 bus 18.8 → 15.9; Indian-accented English 28.6 → 24.4); zero-shot cut only 3–7% [1]. The big cuts (40–80% of errors) came from LLMs fine-tuned on the task [1].
2. **At Voicewell's error level, published gains are small and sometimes vanish.** On conversational speech the fine-tuned corrector gained least (SwitchBoard 15.7 → 14.1, CORAAL 21.4 → 19.2) [1]. On child–adult conversations at 40–66% WER, a fine-tuned 8B LLM cut 6% of errors from Whisper's output (46.7 → 44.0) and 24% from a CTC recogniser's (66.3 → 50.6), mostly by fixing spelling [5]. KIT found an LLM corrector unusable on a 37.8%-WER test set: "the LLM cannot refine the N-best list given the poor WER", and it wrote long, repetitive output, so they turned it off [10]. The one translation result near 40% WER is older and not an LLM: translating the recogniser's whole lattice instead of its best guess raised BLEU from 37.4 to 38.7 on phone calls at 36.4% WER, and from 13.0 to 14.7 at 65.3% WER, recovering about an eighth and a third of the way to the best path in the lattice [11].
3. **They fix wrong words, not missing ones, and Voicewell's losses are mostly missing words.** Every gain above is on words the recogniser heard wrong. LLM correctors tend to *add* deletions, by tidying speech to read fluently [2]. HyPoradise reports an LLM can sometimes restore a word absent from every alternative, shown only on made-up examples [1]. **[inferred]** With 4.9 misheard against at least about 31 gone per 100 words, text repair can reach only a small part of the 12.3 points hearing loses; the 74.3% right Drowned-word guesses are the in-house case where it already works, because there the candidates exist.
4. **Unguarded, they break right words often.** Text-only correction by Gemini 2.5 Flash broke 13–32% of transcripts that were already fully right; hearing the audio as well cut that to 1–3% [4]. GPT-3.5 correcting Whisper Tiny improved 26–30% of sentences and worsened 5–6% [3]. On a good recogniser it made things worse overall (Whisper Large: 3.11% → 3.34%) [3]; on Japanese with low error rates, single-LLM correction was worse than none on most sets, and one LLM pushed a set's CER from 3.7% to 10.2% with repetition [12]. GPT-3.5 told to refine both transcript and translation, without training, raised WER (10.65% → 12.67%) and lowered BLEU (29.4 → 27.0) while raising COMET [9].
5. **What keeps them honest, in order of evidence.** (a) Give the alternatives, not just the best guess: N-best beats 1-best for every corrector tested [2][1][8], and lattices beat 1-best for translation [11]. (b) Only let it touch doubtful places: correcting only sentences or words the recogniser was unsure of kept good transcripts from damage and still won 20–30% of errors on a weak recogniser [3]; putting word confidence into the prompt cut 10% more errors than plain correction on spontaneous disordered speech [6]. (c) Keep the heard words as the input and cap how much may change: translation that ignores the transcript "drifts" (BLEU 12.0) [9]; one study threw out any output more than 3 words longer than the input [5]. (d) Check before and after: a detect-correct-verify chain cut 9–21% of errors while keeping right text [7]; combining several LLMs' corrections cancelled one LLM's hallucinations [12]. (e) Don't ask the model how sure it is: an LLM's stated confidence in its own translation barely correlates with its internal certainty [16].
6. **Conversation context helps only when the context is right.** Refining speech translation with the 3 previous sentences added 0.3–0.6 BLEU on top of refinement (fine-tuned Mistral 12B, about 10.6% WER) [9]; dialogue state from a task assistant raised correction recall 34% with precision unchanged [14]. But feeding the previous 1 or 3 *recognised* turns made correction worse in child conversations (CTC recogniser 50.6 → 53.0 and 55.0% WER) "likely due to error propagation from previous utterances" [5], and a 2026 study warns that relying on earlier transcripts "can propagate recognition errors" [15]. **[inferred]** At 40% WER, Voicewell's conversation history is itself heavily misheard, so its value as evidence is uncertain.
7. **Korean and other verb-final targets: almost nothing.** I found no study of an LLM translating noisy English recognition into Korean or Japanese and measuring repairs. Nearest: Japanese error correction helped at higher error rates (Whisper large-v3 12.9% → 7.8% CER) but hurt at low ones, where "the impact of the errors or hallucinations generated by the LLM may be greater" [12]; Korean question answering is "particularly sensitive to single-character ASR errors", and telling the LLM the text "may contain typos or errors" did not help [13]. GenTranslate's LLM merging of 5 translation guesses gained most on its English→Persian/Japanese/Chinese set (+5.9 BLEU on average) [8].
8. **Marking a repair for the reader: not found.** No study tests how readers take an LLM's repair marked as such. The related evidence is in `changing-text-already-shown.md`: Google dropped confidence colouring as distracting; Amazon suggests italics for words still changing. Voicewell's bracketed Guessed words are the only marked-repair practice I know of with numbers.

## 1. Correcting recognition errors with an LLM

### How much it recovers

| Study | Speech | Recogniser's error | LLM, how used | After | Share of errors removed |
|---|---|---|---|---|---|
| HyPoradise [1] | CHiME-4 bus noise | 18.8% WER | GPT-3.5, 5-best, 0-shot / 10-shot | 17.6 / 15.9 | 6% / 15% |
| HyPoradise [1] | Indian-accented English | 28.6% | same | 27.6 / 24.4 | 3% / 15% |
| HyPoradise [1] | CHiME-4 | 11.1% | LLaMA fine-tuned (LoRA) | 6.6 | 41% |
| HyPoradise [1] | SwitchBoard phone conversation | 15.7% | same | 14.1 | 10% |
| HyPoradise [1] | CORAAL conversation | 21.4% | same | 19.2 | 10% |
| Ma et al. [2] | Artie, Conformer transducer | 23.7% | ChatGPT, 5-best, 0-shot | 18.7 | 21% |
| Ma et al. [2] | TED-LIUM3, Whisper | 3.9% | same | 5.8 | worse |
| Naderi et al. [3] | LibriSpeech other, Whisper Tiny | 17.0% | GPT-3.5, 1-best | 14.9 | 13% |
| Naderi et al. [3] | LibriSpeech clean, Whisper Large V3 | 3.1% | same | 3.3 | worse |
| Xu, Feng et al. [5] | Child–adult conversation, Whisper small | 46.7% | LLaMA 3.1 8B fine-tuned, 5-best | 44.0 | 6% |
| Xu, Feng et al. [5] | Same, fine-tuned CTC recogniser | 66.3% | same | 50.6 | 24% |
| RobustGER [17] | noisy speech | not given in abstract | fine-tuned, noise-aware | | "up to 53.9%" |

- **The weaker the recogniser, the more room, until it is too weak.** Naderi: "less competitive ASR models … leave more room for improvement", but on harder speech the gains shrank and an example with "too many errors" was beyond repair: the LLM cannot rebuild names "without acoustic context" [3]. KIT dropped LLM correction at 26–38% WER [10].
- **The kind of recogniser matters.** In the child study, almost all the gain on the CTC recogniser came from spelling errors, because a CTC model spells by characters; on Whisper, which already writes real words, the LLM barely helped [5]. Voicewell hears with Omnilingual CTC (ADR 167). **[inferred]** Its spelling slips are the part an LLM fixes most reliably, but the word scorer already merges spellings across Phones.
- **Fine-tuning versus prompting.** Every large gain needed fine-tuning [1][5][17]. Haiku cannot be fine-tuned by Voicewell, and training a model of our own is out of scope (#527). Few-shot examples were worth about as much again as zero-shot [1][2].

### Which errors it fixes

- **Wrong words**, especially sound-alikes ("dam your impertinent sur" → "damn your impertinent sir") [3]; Japanese homophones written with the wrong characters [12].
- **Not missing words.** ChatGPT's corrections had "many more deletion errors than in the baseline", from removing "redundant spoken words" to "make the transcription more fluent" [2]. HyPoradise says an LLM "can even correct missing tokens that are exclusive from hypotheses list", shown on made-up sentences, with results varying by run [1]. I found no study measuring how often an LLM correctly restores a word that left no trace in the recogniser's output, nor one on gaps marked like Voicewell's "…".
- **Who said it.** A 2024 challenge (GenSEC, at IEEE SLT) had a track for correcting who said each word from text alone; I found no first-party result showing an LLM doing this well. **[inferred]** Text gives an LLM little to go on for "who", and wrong speakers make up much of Voicewell's error.

## 2. How often it fixes what was right

| Study | What was measured | Result |
|---|---|---|
| Kudryavtsev et al. [4] | Transcripts already fully right that text-only Gemini 2.5 Flash correction broke | 13–32% of its own drafts, 4–18% of another recogniser's; with the audio, 1–7% |
| Naderi et al. [3] | Sentences improved / worsened / unchanged, Whisper Tiny + GPT-3.5 | clean: 26% / 5% / 69%; harder speech: 30% / 6% / 64% |
| Ma et al. [2] | ChatGPT on the best guess only | WER 6.90 → 8.25: "many unnecessary changes" |
| Ko et al. [12] | Japanese, low CER | single-LLM correction worse than none on most sets; one LLM repeated a phrase about 11 times |
| Dou et al. [9] | GPT-3.5 refining transcript and translation, untrained | WER 10.65 → 12.67 |

- Kudryavtsev et al. argue that one overall error figure "hides what they fix and what they break", and recommend reporting repairs, damage and added words separately [4]. Their medical-dictation result shows why: added words cancelled the whole net gain.
- I found no study that counts how often an LLM translating noisy speech changes what the speaker meant. **[inferred]** The repair/damage split above is the nearest measure, and it is what #760 should count on Voicewell's clips.

## 3. Translating misheard speech directly

- **Translating the alternatives beats translating the best guess.** Sperber et al. translated Spanish phone calls from the recogniser's lattice, each path with its chance. BLEU, 1-best → lattice (→ the lattice's best path, an oracle) [11]:
  - Fisher, strangers talking, 36.4% WER: 37.4 → 38.7 (→ 47.8).
  - Callhome, family talking, 65.3% WER: 13.0 → 14.7 (→ 18.5).
  - The model was trained for this; it is not an LLM.
- **LLMs merging several guesses.** GenTranslate has an LLM merge the translation model's 5 best translations: +1.8 to +5.9 BLEU on average across test sets; on English→Japanese CoVoST-2 about 24 → 29 BLEU [8]. On German→English, merging the *recogniser's* 5 best before translating did worse than merging translations (40.6 against 41.6 BLEU; plain cascade 39.7) [8]. The authors warn that too many alternatives "increases the miscorrection and hallucination" [8].
- **Refining transcript and translation together.** A fine-tuned Mistral 12B, given the recogniser's text and its translation and asked to fix both, raised English→German BLEU from 29.4 to 32.8 and COMET from 0.767 to 0.822, and WER fell from 10.65% to 9.29% [9]. With 3 previous sentences: BLEU 33.4, COMET 0.829 [9]. Untrained GPT-3.5 doing the same made the transcript worse [9]. These are at about 10% WER, not 40%.
- **Older evidence that LLMs tolerate noise**, from `translating-unfolding-speech.md`: a lightly fine-tuned Llama-2 translator held up better than a dedicated one on 17%-WER input, and a topic-and-names summary in the prompt was worth about 5 BLEU for live English→German [that note's 9][that note's 11].
- **Not found:** any study of an LLM translating meeting speech at around 40% WER with "…" gaps, wrong speakers, or conversation context, and reporting how often the translation states something the speaker did not mean.

## 4. What keeps it honest

| Guard | Evidence | Voicewell has |
|---|---|---|
| Alternatives with chances instead of one guess | N-best beats 1-best for correction [1][2] and translation [8]; lattices beat 1-best at 36–65% WER [11] | Each spot's candidates and chances, used today only for Drowned words |
| Only doubtful places may change | Confidence gating kept strong transcripts safe [3]; confidence in the prompt cut overcorrection [6] | The word scorer's chance of the shown word |
| The heard words stay the input; output size capped | Without the transcript, translation drifts [9]; outputs over +3 words discarded [5] | Today's prompt translates only what is there |
| Detect, correct, then verify | 9–21% of errors removed while keeping right text [7] | Not used |
| Several answers combined | Cancelled one LLM's hallucinations in Japanese [12]; local agreement in `translating-unfolding-speech.md` | Not used |
| Hearing the audio | Broken right transcripts 13–32% → 1–3% [4] | Haiku hears no audio |
| Asking the model how sure it is | Stated confidence barely tracks internal certainty [16] | Not used; **[inferred]** should not be relied on |
| Marking repairs for readers | Not found | Brackets on Guessed words (ADR 165) |

**[inferred]** These line up with how Drowned-word guessing already works: Haiku chooses at a known doubtful place, from candidates with chances, with the conversation, after the speaker has moved on, and the result is marked. That is the most guarded form in the literature, and it scores 74.3% right. Extending repair to the 4.9 misheard words per 100 would need the word scorer's chance to say which shown words are doubtful; extending it to the missing ones has no published support.

## 5. Korean and other verb-final languages

- **Japanese error correction** (Ko, Li, Yang, Kawahara [12]): on one set Whisper large-v3 went from 12.9% to 7.8% CER with a fine-tuned LLM, and 7.1% when several recognisers' guesses and several LLMs' corrections were merged. On a set already at 2–6% CER, single-LLM correction was mostly worse. Gains came mainly from homophones and short sentences; LLMs also "over-correct" fillers such as えーっと.
- **Korean** (Jung and Choi [13]): spoken question answering from noisy Korean recognition. Answers held up to about 7% CER and fell sharply beyond; at about 50% CER the best LLMs kept only about 67% of their clean F1. Of one-character errors, 88% were in content morphemes and 12% in particles. A prompt warning that the text "may contain typos or errors" was "not a reliable remedy". An audio-hearing model beat the text cascade under heavy noise. Synthetic speech, not real conversation.
- **English→Japanese translation**: GenTranslate's merging raised CoVoST-2 English→Japanese from about 24 to about 29 BLEU, part of its largest English→X gain [8].
- **Not found:** anything on whether repairing mishearing helps more or less when the target puts the verb last. **[inferred]** A Korean sentence can't be finished until its verb is known; a misheard or missing English verb therefore damages the end of the Korean sentence, which is also the part `translating-unfolding-speech.md` says readers wait for.

## 6. What this suggests for #760

**[inferred]** throughout.

- Expect a few points of Translation closeness at most, not most of the 12.3 hearing loses: the published gains at high error rates are around 5–15% of errors without fine-tuning, and Voicewell's losses are mostly words with nothing to repair from.
- Count repairs and damage separately, as [4] does, not only chrF: how many misheard words a repairing prompt fixed, how many right words it changed, how many words it added that were never said.
- Try the guarded form first: give Haiku each spot's candidates with chances, let it change only spots whose shown word has a low chance, and have it return each repair separately so the app can mark it as Guessed words are marked.
- Compare against a cheaper alternative: show the candidates without letting Haiku pick, and see whether translation closeness moves at all.

## Sources

1. Chen et al., "HyPoradise: An Open Baseline for Generative Speech Recognition with Large Language Models", NeurIPS 2023 Datasets and Benchmarks, Tables 2 and 3. https://arxiv.org/abs/2309.15701
2. Ma et al. (Cambridge), "Can Generative Large Language Models Perform ASR Error Correction?", 2023, Table 2 and Table 6. https://arxiv.org/abs/2307.04172
3. Naderi, Hermann, Nanchen, Hovsepyan and Magimai.-Doss (Idiap), "Towards interfacing large language models with ASR systems using confidence measures and prompting", Interspeech 2024, Tables 3–5. https://arxiv.org/abs/2407.21414
4. Kudryavtsev, Borodin, Vasiliev, Gorodnichev and Mkrtchian, "Text-Only LLM Correctors Break Correct Transcripts: A Repair-Damage Analysis of Audio Grounding in ASR Error Correction", arXiv 2610.30385, October 2026 (submitted to ICASSP 2027). https://arxiv.org/abs/2610.30385
5. Xu, Feng, Kim, Bishop, Lord and Narayanan, "Large Language Models based ASR Error Correction for Child Conversations", Interspeech 2025, Tables 1–3. https://www.isca-archive.org/interspeech_2025/xu25g_interspeech.pdf
6. Hernandez, Arias Vergara, Maier and Pérez-Toro, "Confidence-Guided Error Correction for Disordered Speech Recognition", arXiv 2509.25048, 2025 (abstract only read). https://arxiv.org/abs/2509.25048
7. Fang et al., "Fewer Hallucinations, More Verification: A Three-Stage LLM-Based Framework for ASR Error Correction", ASRU 2025 (abstract only read). https://arxiv.org/abs/2505.24347
8. Hu et al., "GenTranslate: Large Language Models are Generative Multilingual Speech and Machine Translators", ACL 2024. https://arxiv.org/abs/2402.06894
9. Dou, Tian, Lyu, Zhu, Li and Guo, "Speech Translation Refinement using Large Language Models", arXiv 2501.15090, 2025. https://arxiv.org/abs/2501.15090
10. Koneru, Nguyen, Pham, Liu, Li, Waibel and Niehues (KIT), "Blending LLMs into Cascaded Speech Translation: KIT's Offline Speech Translation System for IWSLT 2024", IWSLT 2024. https://arxiv.org/abs/2406.16777
11. Sperber, Neubig, Pham and Waibel, "Self-Attentional Models for Lattice Inputs", ACL 2019, Section 5 and Table 4. https://arxiv.org/abs/1906.01617
12. Ko, Li, Yang and Kawahara, "Benchmarking Japanese Speech Recognition on ASR-LLM Setups with Multi-Pass Augmented Generative Error Correction", arXiv 2408.16180, 2024. https://arxiv.org/abs/2408.16180
13. Jung and Choi, "Analyzing Error Propagation in Korean Spoken QA with ASR-LLM Cascades", arXiv 2605.17443, 2026. https://arxiv.org/abs/2605.17443
14. Asano et al., "Contextual ASR Error Handling with LLMs Augmentation for Goal-Oriented Conversational AI", COLING 2025 Industry Track (abstract only read). https://arxiv.org/abs/2501.06129
15. Li et al., "Multimodal Conversational Context for LLM-Based ASR: Data Construction, Training, and Benchmark", arXiv 2609.19765, 2026 (abstract only read). https://arxiv.org/abs/2609.19765
16. Marashian, Palmer and von der Wense, "Speaking in Self-Assessing Tongues: On the Verbalized Confidence of LLMs in Machine Translation", arXiv 2606.17234, 2026 (abstract only read). https://arxiv.org/abs/2606.17234
17. Hu et al., "Large Language Models are Efficient Learners of Noise-Robust Speech Recognition" (RobustGER), ICLR 2024 (abstract only read). https://arxiv.org/abs/2401.10446
