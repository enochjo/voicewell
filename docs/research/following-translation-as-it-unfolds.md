# Following speech translated into Korean as it unfolds: what helps the reader, and what misleads them

Research done on 2026-12-12 for issue #758, part of the map #756. The question: what lets a reader who knows no English follow speech translated into Korean, a verb-final language, while it is still being spoken, closely enough to reply in time, and what misleads them? The sources are studies of human simultaneous interpreters, reader and listener studies of live translation, first-party product pages and developer docs, and papers on how live translation is judged. Anything a source does not say directly is marked **[inferred]**. "Not found" means I looked and found nothing first-hand.

This note builds on two earlier ones and does not repeat them:

- `what-live-caption-readers-value.md` (**[RV]**): delay matters about as much as errors, about 5 s breaks taking part in a conversation, readers who know none of the spoken language read every word, and text that vanishes before it is read frustrates them.
- `translating-unfolding-speech.md` (**[TU]**): how machines translate a growing transcript (re-translation, masking, biasing, wait-k, local agreement), the delays and rewrite rates they report, and the bias of judging order-keeping Japanese against reordered references.

A few words used below:

- **Ear-voice span (EVS)**: how far behind the speaker an interpreter is, in seconds or words.
- **Chunk**: a short piece of a sentence that an interpreter or system translates as one unit, often a clause or phrase of a few words.
- **Chunk-wise monotonic translation**: translating chunk by chunk in the speaker's order, each chunk turned into natural target-language words, instead of reordering the whole sentence.
- **Anticipation**: an interpreter saying something, usually a verb, before the speaker has said it.
- **Predicate**: the verb at the end of a Korean clause together with its endings, which carry tense, negation, politeness and whether it is a question. **[inferred]** This is standard Korean grammar, not from a source below.

## The short answer

1. **Interpreters into Korean start about 3 s in, before the sentence ends, and lagging longer makes them worse.** Eight professionals interpreting English TV news into Korean started speaking a typical 3 s after the English sentence began, once they had heard about 8 of its 13 words. Sentences they started more than 4 s late were accurate 67% of the time, against 83% when they started within 2 s, and a late sentence dragged the next one down too (39% against 60% accurate) [1]. English to Japanese interpreters show the same typical 3.2 s lag [2]. Google's Meet team found 2–3 s "sort of a sweet spot" for spoken translation [13]. Voicewell's translated words first appear a typical 3.88 s after they are spoken and are final at 4.01 s (map #756): at the edge of where interpreters already lose accuracy.
2. **The interpreter's unit is a short clause, finished in the listener's language, in the speaker's order.** Interpreters cut long sentences into several smaller sentences and keep the source order where they can [3][4]. In a Japanese dataset built to copy this, a typical English sentence of 16 words became about 3.3 chunks, about 5 words each **[inferred: the paper gives 15.86 words and 3.28 chunks per sentence]** [4]. The cost is length: Japanese that keeps English order ran about 36% longer than ordinary translation (28.4 against 20.8 words) [4]. **[inferred]** For Korean, a unit that ends with its own predicate can be read as a finished statement. A cut-off start of a longer Korean sentence can't, because the words that say "did", "didn't", "will" or "?" come last.
3. **Into Korean, the danger is committing to an ending too early, more than guessing a verb.** English gives the verb early; Korean needs it last, so English to Korean interpreters must hold the verb in memory while the rest of the clause arrives, which Lee calls "very risky" for long objects [1]. The guessing studies run the other way (German or Japanese into English or French). There, interpreters guessed the verb in about half of the sentences where they could. Their guesses were rarely wrong (1–4% of cases), and they were about as often deliberately vague ("more general") as exact [5]. In a real meeting, 49 of 78 guesses were exact and the rest approximations [6]. **[inferred]** The lesson that carries over: when unsure, say less but say it right, rather than say something specific that may be wrong.
4. **Interpreters almost never take back what they said.** Only 4 of 29 approximations were corrected after the speaker's real words came [6]. In a German to Greek corpus, 12 self-corrections came in 15 minutes and only 2 fixed a guessed verb. Interpreters skip corrections that "would disrupt the flow of the interpretation and cause unease to the audience" [7]. **[inferred]** A design where a shown Korean chunk changes only when its meaning was wrong copies this. Today's design re-sends on every change and rewrites any wording.
5. **Word-by-word Korean is the worst unit, and a sentence draft that keeps changing has no evidence of helping this reader.** A computer study of live translated subtitles found word-by-word display "jerky": some words "flush before the viewer manages to read them" [9]. Readers comprehend less when they can't look back at words already passed [12]. A Czech reader who didn't hear the speaker named "resets and unstable translations" as the main problem with a changing display [10]. For readers who know none of the spoken language, fast changing text and slow settled text gave no significant difference in comprehension (**[RV]**, small samples). Text cut at "idea units" was read better than text cut at random points of the same length [11]. No study tests showing a gist first and the full translation after. None measures what a wrong early draft costs a reader: not found.
6. **Products all say "a few seconds" and "wait for context"; few say what is on screen mid-sentence.** DeepL (November 2026): "One of the biggest challenges in real-time speech translation is knowing when to begin… particularly difficult for languages like German and Japanese", where essential information "can come at the end of a sentence" [14]. Its API sends "tentative" text that changes and "concluded" text that never does [15]. Azure sends draft and final text [17]. Gemini Live Translate balances "waiting for context" against speed and stays "a few seconds behind" [TU 16]. No consumer page (Google, Apple, Samsung, Microsoft Teams, Zoom) says whether its screen shows words, phrases or sentences, or rewrites drafts. None says anything Korean-specific.
7. **Faithful means not copying the interpreter's shortcuts.** Interpreters leave out a lot: 27% of English sentences in the Korean study were not interpreted at all [1], and 33% of content words were missing from English to Japanese interpreting, rising from 19% at the shortest lags to 41% at the longest [2]. Many of these cuts were wrong: 43% of the Japanese interpreters' shortened sentences, and 60% of the badly shortened ones, were judged unacceptable [4]. Researchers call omission "a byproduct of humans' limited working memory" that machines need not copy [3]. **[inferred]** A machine has no such memory limit, so it can keep the interpreter's unit and order without the omissions. The price is longer Korean to read.
8. **"Understood in time" can be measured by asking questions, and errors can be weighted by how much they mislead.** In a 2026 study of 1,738 translated exchanges, whether the receiver could answer key questions from the translation alone tracked usability better (correlation 0.63) than COMET (0.42) or a bilingual expert's quality score (0.56) [18]. An automatic version uses an LLM to ask and answer the questions [19]. Live subtitling's NTR model weighs each error by its effect on meaning: "misleading" 1, a lost idea 0.5, minor 0.25 [20]. No published measure combines comprehension with timing. None separates a rewrite that changes the meaning from one that only rewords: not found.

## 1. What human interpreters do

### How far behind they run

| Study | Direction | Typical lag | What longer lag cost |
|---|---|---|---|
| Lee 2002 [1]: 8 professionals, 30 TV broadcasts, about 800 sentences | English → Korean | 3 s from the start of the English sentence; "66% of the sentence, 8 words, was already perceived" (sentences averaged 4.5 s and 13.3 words) | Over 4 s: 66.8% of sentences accurate, against 82.6% under 2 s. A long lag also hurt the next sentence: 38.6% against 60.0% accurate |
| Cai et al. 2018 [2]: 88 interpretations | English → Japanese | 3.17 s average, 22.90 s at most | Missing content words rose from 19.3% in the shortest-lag quarter to 41.1% in the longest |

- Lee: "When the EVS is lengthened, Korean interpreters increased the speed of their target language (TL) delivery to catch up." Korean also takes more room than English: about 310 Korean syllables a minute for 160 English words [1].
- Lee explains why interpreters into Korean can't simply wait for the sentence to end. They hear the English verb early but must say it last, so "if a long noun clause were used as the object of a verb, it would be very risky for the interpreter to wait until the end of the noun clause while holding the main verb in his memory" [1].
- **[inferred]** Lee's 3 s is measured from the start of the sentence. Voicewell's First shown is measured from each word. By the start-of-sentence measure, a typical interpreter has started speaking before the English sentence (4.5 s) has ended.

### What unit they speak in

- **Japanese into English** (He, Boyd-Graber and Daumé, 2016): "human interpreters regularly apply several effective tactics to reduce translation latency, including sentence segmentation and passivization." Interpreted text has "fewer inversions, especially for verbs", than written translation. Interpreters agreed with each other on where to split a sentence 73.7% of the time [3]. Splitting means "humans try to incorporate new information into the precedent partial translation", for example by starting a new sentence joined with "and", instead of gluing fragments together [3].
- **English into Japanese** (Doi et al., 2024): a dataset of 511 English sentences translated chunk by chunk in English order, as interpreters try to [4].
  - 3.28 chunks per sentence on average.
  - Keeping English order made the Japanese longer: 28.38 words per sentence against 20.81 for an ordinary translation and 18.73 for real interpreters.
  - Order broke most often at a noun followed by its description (relative clauses and the like). Translators handled breaks by repeating a phrase (301 times), putting it off to later (173) or dropping it (36).
  - Live translation systems scored higher against these order-keeping references than against ordinary ones, so ordinary references undersell them [4] (as **[TU]** found with Simul-COMET).
- **Not found:** any study of chunk length or segmentation by English to Korean interpreters.

### Guessing ahead, and how often it goes wrong

All of these studies go from a verb-final language into a verb-early one. That is the reverse of Voicewell's direction.

| Study | Direction | How often they guessed | How often the guess was wrong |
|---|---|---|---|
| Jörg 1995, via Pöchhacker and Stögerer [5]: 12 interpreters, 26 sentences likely to need a guess | German → English | About half (mean 52%) | 1–4% wrong. Exact 24–35%, deliberately more general 15–25% |
| Stögerer 2019, same source [5] | German → French | 47% | 8.7–14.4% wrong |
| Van Besien 1999 [6]: real meeting, about 55 min | German → French | 78 guesses, one every 85 s, 60 of them verbs | 49 exact, 29 approximations |
| Liontou 2011 [7]: 15-minute corpus | German → Greek | 17, about one a minute, all where the word order differed | n/a |
| Grissom et al. 2016 [8]: non-interpreters choosing among 4 final verbs | Japanese | n/a | 81.1% right with only the verb missing; 54.2% with part of the sentence shown (chance 25%) |

- **[inferred]** Into Korean the interpreter rarely needs to guess a verb, because English supplies it. What can still be wrong too early is the Korean predicate's endings when the English clause isn't finished: a negation, condition or question that comes later in the English ("…, unless we cancel", "…, right?") changes how the Korean clause must end. The interpreters' answer to uncertainty, saying something more general but true, applies.

### Correcting themselves

- Van Besien: "In four cases the approximation was repaired after hearing the source constituent." The other 25 approximations stood [6].
- Liontou: 12 self-corrections in 15 minutes; "only two cases did concern the 'correction' of an anticipated verb". Interpreters may leave an error alone because a correction "would disrupt the flow of the interpretation and cause unease to the audience" [7].
- **Not found:** a listener study measuring what an interpreter's correction, or an uncorrected wrong guess, costs the listener's understanding. Petite (2005) classifies interpreters' repairs but gives no listener data (abstract only) [21].

### Leaving things out

- English → Korean: of 555 English sentences, "only 407 sentences were simultaneously interpreted into Korean" [1], so about 27% were not interpreted at all **[inferred: arithmetic]**.
- English → Japanese: "46,568 content words, 33.1% of which were missing". Adverbs and deeply nested words were dropped most, and faster speech meant more omission [2]. The same paper cites Barik: highly qualified interpreters omit 5–10%, less qualified ones 20–25% [2].
- Doi et al.: 43.12% of interpreters' shortened sentences and 60.00% of badly shortened ones were judged unacceptable [4].
- He et al.: generalisation and omission are "a byproduct of humans' limited working memory" [3].

## 2. Readers of live translation: what was measured

There are few reader studies. Most measure delay, reading speed or preference, not understanding.

- **Word by word, blocks, or scrolling lines** (Karakanta, Papi, Negri and Turchi, 2021). This was a computer study of English → Italian, German and French with no human readers [9].
  - Word by word was fastest (English → Italian, 1.8 s delay), but 61% of its subtitles stayed within 21 characters a second, the reading speed TED uses for its subtitles. At the end of each utterance, systems "emit all remaining words at once", leading to "a jerky display of words, where some words remain on screen for a long time and others flush before the viewer manages to read them".
  - Blocks were slowest (4.7 s), and only 38% stayed readable.
  - Scrolling lines took 4.1 s with 79% readable, about "0.6 seconds" faster than blocks.
  - They cite eye-tracking showing that word-by-word subtitles keep viewers' eyes on the text about 90% of the time [9]. That is in line with **[RV]**.
- **A changing translation in limited space** (Macháček and Bojar, 2020) [10].
  - The design argues some flicker is "partially desired" because it "comforts the user in knowing that the system is not stuck".
  - One Czech reader who didn't hear the English rated 7 minutes live. "The main problem that the user reported was limited readability due to resets and unstable translations", while small wording changes "did not distract from reading".
  - With a one-line window, the reader rated it "horrible" 35% of the time. With two lines, that fell to 11%.
  - A single reader is an anecdote, not a result.
- **Comprehension against the same group's flicker** (Javorský, Macháček and Bojar, 2022): already in **[RV]**. Their first version, titled "Comprehension of subtitles from re-translating…", concluded that layout and flicker had "a little effect on comprehension" next to translation quality and the reader's own ability, in a 14-person pilot [RV 12].
- **Reading research.**
  - Text shown a piece at a time was understood best in pieces of about 12 characters. Pieces cut at idea-unit boundaries beat pieces of the same length cut anywhere (Cocklin et al., 1984, abstract only) [11].
  - When words disappear once the eyes have passed them, so the reader can't look back, comprehension drops (Schotter, Tran and Rayner, 2014, abstract only) [12]. **[inferred]** Text that is rewritten or replaced after reading takes away the same look back.
- **A survey of 110 live translation papers** (Papi, Polák, Bojar and Macháček, 2025): 93 add words without rewriting and 13 re-translate. Few "have examined the impact of SimulST visualization strategies on user comprehension". Rating by readers as it plays exists "only for re-translation systems" [22].
- **Not found:**
  - any study of readers misled by an early wrong translation that is later fixed (a "garden path");
  - any eye-tracking of re-translation flicker;
  - any test of gist first, then full translation;
  - any reader study of live English → Korean or English → Japanese text;
  - any NAIST or NICT listener comprehension test of machine interpreting (Shimizu et al. 2013 used BLEU and RIBES only [23]).

## 3. What products show mid-sentence

Only first-party pages and docs. "Not stated" means the vendor doesn't say.

| Product | Unit shown | Draft that changes? | Delay stated | On word order |
|---|---|---|---|---|
| Gemini 3.5 Live Translate (June 2026) | Not stated | Not stated | "a few seconds behind" [TU 16] | Balances "waiting for context" with speed (Korean post: "맥락을 파악할 때까지 기다리는 것") [TU 16] |
| Google Meet speech translation | Translated speech, with captions | Not stated | "two to three seconds was sort of a sweet spot"; help page: "a few seconds delayed for completeness" [13] | "structurally different languages such as German presented greater challenges" [13] |
| Google Translate Live translate (2025) | Not stated; finds "conversational pauses"; shows both languages' transcripts [TU 17] | Not stated | None | None |
| DeepL Voice, Aure v2 (26 Nov 2026) | API: segments | Yes: "tentative segments are provisional and refined by later updates"; "concluded segments are final and sent only once" [15] | "50% lower median translation delay" than v1 [14] | Knowing "when to begin" is "particularly difficult for languages like German and Japanese" [14] |
| Azure Speech translation (behind Teams) | Growing partial text | Yes: draft then final; an optional "stable partial" setting trades flicker for delay [17] | None | None |
| Microsoft Teams Interpreter | "Simultaneous" (while speaking) or "Consecutive" ("after each speaker finishes") modes [16] | Not stated | "may take longer than the original speech" [16] | None |
| OpenAI realtime translation guide | Text pieces that only ever append in the examples, and audio | Revision not stated | None | Waits "for enough context", which matters across "different sentence structures" [24] |
| Apple Live Translation, Samsung Live Translate, Zoom, Pixel | Not stated | Not stated | None | None (Korean only in language lists) |

- DeepL also claims "32% fewer English-Japanese translation errors than Google Gemini 3.5 Live Translate" [14]. This is DeepL's own comparison, not checked.
- DeepL's guide suggests showing the tentative text "as a live preview that updates in place". Its own example code, though, prints only the concluded text, a sentence at a time [15].
- **Not found:** any first-party page from Papago (Naver) on live speech translation, or any product page that discusses Korean word order.

## 4. How "the reader understood, in time" could be measured

Candidates to replace or sit beside per-word First shown, Final and Erasure for the translated reader.

| Measure | What it captures | Evidence | Gaps |
|---|---|---|---|
| **Key questions answered from the translation** (OUVIA QA Score) [18] | Whether the message got through | Correlation with usability 0.63, against 0.56 for a bilingual expert's score, 0.49 for XCOMET and 0.42 for COMET. A QA Score of about 0.91 matched "usable" (4 of 5) | Human answerers. No timing. One-to-one, English → Portuguese |
| **Automatic key questions** (AskQE) [19] | The same, with an LLM asking and answering, comparing answers from the source with answers from the translation translated back | Beat other no-reference measures at matching human ratings on medical texts [19] | Not tested on live or partial text |
| **Meaning-weighted errors** (NER and NTR models for live subtitles) [20] | Each error weighted by its effect on meaning: 1 if it misleads ("introduce factual mistakes or misleading information"), 0.5 if an idea is lost, 0.25 if minor. 98% is the target | Used by broadcasters and in subtitling research [20][RV 9] | Scored by trained people; delay judged separately |
| **Chunk-wise references** [4] and Simul-COMET [TU 25] | Judge order-keeping Korean fairly | Ordinary references undersell live systems [4] | Japanese only |
| **Flicker counted by edit size** (Normalized Click-N-Edit) [25] | How much on-screen text changed, more finely than erasure | Proposed as "more sensitive to the flickers" [25] | Visual only, not meaning |

- **[inferred]** None of these measures time. A Bench measure for this reader could join them: for each key question about a clause, the time from when the clause was spoken until the reader's screen shows enough to answer it correctly, and stays that way. A shown answer that was wrong, then fixed, would count as misleading for that stretch. Nothing like this was found published, so it would be Voicewell's own.
- **[inferred]** Erasure as it stands counts every reworded Korean word. NTR's split suggests counting separately the rewrites that change an answer (misleading) and those that only reword (cosmetic). Macháček and Bojar's reader was bothered by resets, not by small rewordings [10].

## 5. What this suggests for Voicewell

All of this section is **[inferred]** from the sources above. It is evidence for the map's design tickets, not a decision.

1. **Unit: a short clause, finished in Korean with its own predicate, in the speaker's order.** This is the interpreter's unit [1][3][4]. It reads as a complete statement, and it avoids both the jerky word stream [9] and a sentence-length wait. Long English sentences become several short Korean sentences joined naturally, as interpreters do [3].
2. **Timing: aim to show each clause about 2–3 s after its English starts, and treat over 4 s as a quality loss, not just a delay.** Interpreters lose accuracy past 4 s [1]. Meet's team settled on 2–3 s [13]. Haiku's first words take about 1 s (`haiku-for-live-translation.md`), so most of today's 3.9 s comes from when the app asks, not from Haiku.
3. **Don't show what isn't known yet.** A clause whose English is still open should show nothing (or a quiet "speaking" mark), or a short Korean chunk that is true whatever comes next. It should not show a full Korean sentence whose ending is a guess. When unsure, say less, as interpreters' "more general" guesses do [5].
4. **Once shown, a clause changes only if its meaning was wrong.** Interpreters almost never correct themselves [6][7]. Readers are bothered by resets, not small rewordings [10], and can't look back at text that changes [12]. Wording polish is not worth a change on screen.
5. **Keep everything; don't copy interpreters' omissions.** They are a memory limit, and many are wrong [2][3][4]. Accept somewhat longer Korean instead [4].
6. **Measure what this reader needs.** Replace per-word First shown and Final with a per-clause "answerable at" time, and split Erasure into misleading and cosmetic changes. Keep closeness to the reference, preferably against an order-keeping reference [4][TU 25]. Key questions can be generated once per Test clip, like today's Opus reference [18][19].
7. **Open questions no source answers:** what a wrong early Korean clause costs a reader who later sees it fixed; whether gist first helps; and Korean-specific chunk lengths. These are the cases a prototype or the Bench would have to show.

## Sources

1. Lee, Tae-Hyung. "Ear Voice Span in English into Korean Simultaneous Interpretation." Meta 47(4), 2002, 596–606. https://www.erudit.org/en/revue/meta/2002/v47/n4/008039ar.pdf
2. Cai, Ryu and Matsubara. "Statistical Analyses of Missing Translations in Simultaneous Interpretation Using a Large-scale Bilingual Speech Corpus." LREC 2018 (Table 5, delay; Table 6, delay against missing words). https://aclanthology.org/L18-1676.pdf
3. He, Boyd-Graber and Daumé III. "Interpretese vs. Translationese: The Uniqueness of Human Strategies in Simultaneous Interpretation." NAACL 2016 (Japanese → English interpreters). https://aclanthology.org/N16-1111.pdf
4. Doi, Ko, Makinae, Sudoh and Nakamura. "Word Order in English-Japanese Simultaneous Interpretation: Analyses and Evaluation using Chunk-wise Monotonic Translation." IWSLT 2024. https://arxiv.org/abs/2406.08940
5. Pöchhacker and Stögerer. "50 Years of Research on Anticipation in SI" (poster summarising Jörg 1995 and Stögerer 2019). University of Geneva FTI centenary conference. https://unige.ch/fti/conf1nt100/files/pdf/Pochhacker_Franz_112_Poster.pdf
6. Van Besien. "Anticipation in Simultaneous Interpretation." Meta 44(2), 1999. https://www.erudit.org/en/revue/meta/1999/v44/n2/004532ar.pdf
7. Liontou. "Strategies in German-to-Greek Simultaneous Interpreting: A Corpus-Based Approach." Gramma 19, 2011. https://www.enl.auth.gr/gramma/gramma11/Liontou.pdf
8. Grissom II, Orita and Boyd-Graber. "Incremental Prediction of Sentence-final Verbs: Humans versus Machines." CoNLL 2016. https://aclanthology.org/K16-1010.pdf
9. Karakanta, Papi, Negri and Turchi. "Simultaneous Speech Translation for Live Subtitling: from Delay to Display." MT Summit 2021 workshop. https://arxiv.org/abs/2107.08807
10. Macháček and Bojar. "Presenting Simultaneous Translation in Limited Space." ITAT 2020. https://arxiv.org/abs/2009.09016
11. Cocklin, Ward, Chen and Juola. "Factors influencing readability of rapidly presented text segments." Memory & Cognition, 1984 (abstract only). https://doi.org/10.3758/BF03198304
12. Schotter, Tran and Rayner. "Don't Believe What You Read (Only Once): Comprehension Is Supported by Regressions During Reading." Psychological Science 25(6), 2014 (abstract only). https://journals.sagepub.com/doi/abs/10.1177/0956797614531148
13. Google. "How Google built real-time language translation for Meet", Keyword blog, 11 September 2025; and Google Meet Help, "Use speech translation in Google Meet". https://blog.google/products-and-platforms/products/workspace/google-meet-langauge-translation-ai/ and https://support.google.com/meet/answer/16221730
14. DeepL. Press release on Aure v2, 26 November 2026. https://www.deepl.com/en/press-release/aure-v2
15. DeepL developer docs. "Real-time voice quickstart." https://developers.deepl.com/docs/voice/real-time-voice-quickstart
16. Microsoft Support. "Interpreter in Microsoft Teams meetings and calls." https://support.microsoft.com/en-us/teams/copilot/interpreter-in-microsoft-teams-meetings-and-calls
17. Microsoft Learn. "How to recognize and translate speech" and "Captioning with speech to text" (stable partial results). https://learn.microsoft.com/en-us/azure/ai-services/speech-service/how-to-translate-speech and https://learn.microsoft.com/en-us/azure/ai-services/speech-service/captioning-concepts
18. Attanasio et al. "OUVIA: A User-centered Framework for Measuring Usability of Speech Translation in Real-World Communication Scenarios." arXiv 2606.06177, 2026 (section on QA Score; correlation table). https://arxiv.org/abs/2606.06177
19. Ki, Duh and Carpuat. "AskQE: Question Answering as Automatic Evaluation for Machine Translation." Findings of ACL 2025. https://aclanthology.org/2025.findings-acl.899
20. Romero-Fresco and Pöchhacker. "Quality assessment in interlingual live subtitling: The NTR Model." Linguistica Antverpiensia NS 16, 2017. https://lans-tts.uantwerpen.be/index.php/LANS-TTS/article/view/438
21. Petite. "Evidence of repair mechanisms in simultaneous interpreting: A corpus-based analysis." Interpreting 7(1), 2005 (abstract only). https://benjamins.com/catalog/intp.7.1.03pet
22. Papi, Polák, Bojar and Macháček. "How 'Real' is Your Real-Time Simultaneous Speech-to-Text Translation System?" TACL 2025. https://arxiv.org/abs/2412.18495
23. Shimizu, Neubig, Sakti, Toda and Nakamura. "Constructing a speech translation system using simultaneous interpretation data." IWSLT 2013. https://aclanthology.org/2013.iwslt-papers.3
24. OpenAI Cookbook. "Realtime translation guide." https://developers.openai.com/cookbook/examples/voice_solutions/realtime_translation_guide
25. Han et al. (Samsung Research). "Faster Re-translation Using Non-Autoregressive Model For Simultaneous Neural Machine Translation." arXiv 2012.14681, 2020. https://arxiv.org/abs/2012.14681
