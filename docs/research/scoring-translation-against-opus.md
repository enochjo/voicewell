# Scoring translation against Opus translating the correct words

**Conclusion: keep chrF, the score the Bench already computes, and only change what it is compared with: Claude Opus's Korean of the Answer key's words, made once per Test clip and stored. For English→Korean, chrF agreed with expert human judges as well as the learned scores (COMET, MetricX) and about as well as the LLM judges in the 2025 international metrics contest, costs nothing per run, gives the same number every time, and needs no download. Run each translated Quick look twice over: once on what the Phones heard (the whole system) and once on the Answer key's words fed live through the same translation path (translation alone), so the gap between the two is what hearing costs. Also score Haiku translating the Answer key all at once against Opus: that is the ceiling, how close two good translators get, because no translation scores 100 against one reference. Opus as the reference does favour Claude's wording somewhat; the ceiling run shows how much, and a Korean reader spot-checking a few lines guards the rest. The Opus references cost about 8–15 cents once for the 3 clips. No published live English→Korean system gives a number on our scale, so the yardstick is our own ceiling, not an outside score.**

Research done on 2026-12-05 for ticket #522 (map #514) from the 2025 metrics contest's findings paper, Anthropic's price list, model cards on Hugging Face, the 2025 live-translation contest's pages, the repo's Bench code and Test clips, and the earlier note `translating-unfolding-speech.md`. Nothing paid was called. Anything a source does not say directly is marked **[inferred]**.

A few words used below:

- **Reference**: a translation the Bench treats as correct and compares the live Korean with. Here: Opus translating the Answer key.
- **chrF**: counts how many short runs of letters (1 to 6 characters) the live Korean shares with the reference, 0–100. It needs no model. `src/voicewell/bench/replaying/translating.py` already computes it, with the same settings the contest used (6 characters, recall weighed double, spaces ignored).
- **chrF++**: chrF plus pairs of whole words. **BLEU**: shares of whole words and word runs; for Korean it needs a Korean word splitter.
- **Learned scores** (COMET, xCOMET, MetricX): a neural model trained on people's ratings reads the English, the reference and the translation and gives a number.
- **LLM judge**: a large language model asked to rate the translation (GEMBA is the published prompt).
- **System level / segment level**: whether a score picks the better of two *whole systems* correctly (what the Bench asks: is this change better than main?), or picks the better of two translations of *one sentence*.

## 1. Which score agrees with people, for English→Korean

The WMT25 shared task on translation evaluation (the yearly contest where scores are checked against professional human ratings) had English→Korean for the first time, rated by professionals with MQM, the detailed error-marking method [1, §3.2]. Its per-language table gives, for English→Korean [1, Table 19]:

| Score | Picks the better system (higher is better) | Picks the better sentence |
|---|---|---|
| chrF | 0.852 (rank 2) | 0.465 |
| BLEU (Korean word splitter) | 0.827 | 0.466 |
| COMET-22 | 0.806 | 0.474 |
| MetricX-25 (Google) | 0.852 (rank 2) | 0.456 |
| GEMBA-v2 (LLM judge, no reference) | 0.901 (rank 1) | 0.471 |
| Gemini 2.5 Pro as judge | 0.896 (rank 1) | 0.485 |
| GPT-4.1 as judge | 0.878 | 0.503 (rank 1) |
| Claude 4 as judge | 0.915 (rank 1) | 0.476 |
| Best overall (TASER, with reference) | 0.901 (rank 1) | 0.499 (rank 1) |

System level is "soft pairwise accuracy": how often the score agrees with people on which of two systems is better, credited by how sure each side is. Sentence level is pairwise accuracy with ties handled [1, §4.2].

- **Across all 14 language pairs with references**, the organisers' headline: large LLM judges lead at the system level, "while reference-based baseline metrics outperform LLMs at the segment level"; chrF averaged 0.800 system / 0.588 sentence, COMET-22 0.718 / 0.574, Claude 4 as judge 0.850 / 0.350 [1, abstract, Table 4]. The paper's title says it: "References Still Help".
- **For Korean**, chrF ties MetricX and beats COMET at picking the better system, and every score is within a few hundredths at the sentence level. LLM judges are ahead at the system level by about 0.05.
- **[inferred]** That 0.05 edge does not pay for itself on the Bench: with 3 clips, ADR 144 already says a few points is a tie, and an LLM judge gives a slightly different number each run, which adds noise exactly where the Bench is weakest. chrF gives the same number every time.
- chrF++ and BLEU bring nothing here: BLEU was no better for Korean, and Korean words carry their grammar endings, so whole-word matches are rarer **[inferred]**.

## 2. What each costs and whether it runs on the 8 GB Mac

The Typical table's first 3 Test clips hold **1,113 English words** in 73 turns, 2 minutes each (counted from `bench/test-clip-sets/…/set.json`). Prices from Anthropic's list [2]: Opus 5.5 $4 per million tokens read, $20 written; Haiku 5.5 $0.10 / $0.50. Token rates from `haiku-for-live-translation.md`: about 1.8 tokens per English word read, 3.2 per English word written as Korean.

| Score | On the Mac? | Cost per translated run | Same number every run? |
|---|---|---|---|
| chrF (today's code) | Yes, instant, no download | $0 | Yes |
| COMET-22 (`Unbabel/wmt22-comet-da`, Apache licence) | Likely: a 2.3 GB model [3] on the processor, a minute or two **[inferred]**; adds the `unbabel-comet` package, whose own pins may fight the repo's pinned PyTorch **[inferred]** | $0 | Yes |
| MetricX-24 hybrid large (Google, Apache) | Tight: 4.9 GB on disk [3]; the XL (15 GB) and XXL (52 GB) don't fit | $0 | Yes |
| xCOMET-XL / CometKiwi | XL is 14 GB, too big; both are licensed non-commercial only (CC BY-NC-SA) [3] | — | — |
| Opus as judge | Calls Anthropic | about $0.10 (3 clips × about 3,600 tokens read and 1,000 written) **[inferred]** | No |

The **reference itself** is made once per clip and stored, since the Answer keys never change: about 2,500 tokens read and 3,600 written for the 3 clips, **about $0.08**, maybe $0.15 if Opus thinks first. All 30 Typical table clips would be under $1 **[inferred]**.

One more reason to stay with chrF: COMET and MetricX score one sentence against its own reference sentence. The live Korean comes in Bubbles that don't line up with the Answer key's turns, so they would first need lining up (the speech-translation contests use a tool, mwerSegmenter, that re-splits the output to match the reference by fewest word edits). chrF can score each clip's whole Korean against its whole reference with no lining up, as the Bench does today **[inferred]**.

## 3. Is Opus a fair reference for Haiku?

Not completely. Three published effects point the same way:

- **A reference's style decides who wins.** Freitag et al. showed that the kind of reference (stiff "translationese" against natural) changes which systems a score prefers [4]. A Claude reference will share Claude's word choices, and chrF rewards shared letters, so Haiku gains a little for sounding like Opus rather than for being right **[inferred]**.
- **LLM-made test material favours its maker.** Google and ETH researchers found "LLM-generated benchmarks systematically favor the model that created them", worse when the same model also judges [5].
- **LLM judges prefer their own writing** [6]. Opus judging Haiku would stack both.

How much it matters here: the Bench never compares Haiku with another vendor; it compares this week's Voicewell with last week's, both translated by Haiku. A shared lean toward Claude's style lifts both sides about equally, so the *difference* the Bench reports should hold **[inferred]**. It matters only if someone reads the number as "how good is Haiku compared with Google".

Guards, cheapest first:

1. **Measure the lean with the ceiling run** (section 4): Haiku translating the Answer key all at once, scored against Opus. If that lands near 100, the reference is basically Claude's own phrasing and the score is inflated; well below 100 means Opus is translating differently enough to keep Haiku honest **[inferred]**.
2. **Ask Opus for plain, faithful Korean** (keep names, no smoothing of disfluencies the speaker said), so the reference rewards accuracy, not polish **[inferred]**.
3. **A Korean reader spot-checks** ten or so lines of the reference once, when it is made. Free of API cost; catches Opus mistakes that every later run would otherwise be marked against.
4. A second reference from a different model family would dilute the lean, but the owner chose Opus, and a non-Claude service would cost money; not recommended now.

Not a fix: the known word-order bias. Translations made after the fact put the Korean verb at the end of a whole sentence; good live Korean often follows English order more, and gets marked down for it (shown for Japanese) [7]. It lowers every run equally, so it doesn't distort before/after comparisons **[inferred]**.

## 4. Separating "heard wrong" from "translated wrong"

Speech-translation research commonly scores the same translator twice, on the recogniser's text and on the true transcript, and reads the difference as what hearing costs; Wang et al. did this for LLM live translation on 17%-wrong recogniser output (`translating-unfolding-speech.md` [9]) **[inferred as general practice]**. For the Bench that means three numbers per clip, all against the same Opus reference:

| Number | What feeds the translator | Shows |
|---|---|---|
| **A. Whole system** | what the Phones heard, live, as today | what a reader gets |
| **B. Translation alone** | the Answer key's words, released live at the times they were said, through the same Bubbles and Haiku | what live translation loses with perfect hearing |
| **C. Ceiling** | the Answer key, translated by Haiku all at once | how close two good translators get |

- **C − B** is what translating live costs; **B − A** is what hearing costs. That replaces today's Translation closeness, which measures only something like C − B, and on the heard words rather than the true ones (GLOSSARY.md).
- **[inferred]** B needs a stand-in that hands the Answer key's words to Bubbles on the session clock as if heard: new Bench code, a spec matter. It doubles a translated run's Haiku time (about 7 more minutes, ADR 144) and costs under 3 cents of Haiku per run (`haiku-for-live-translation.md` puts an hour at $0.06–0.33). C is one Haiku call per clip, a fraction of a cent; it could even be stored with the reference, but then it would go stale when the Haiku prompt changes.
- Speaker labels: A includes words under the wrong person; B and C don't. Translation scores shouldn't care who said it, so all three should score the clip's Korean in time order without speakers **[inferred]**.

## 5. A yardstick from published live systems

- **The live-translation contest has never had Korean.** IWSLT 2025's simultaneous track had English→German, Chinese and Japanese and Czech→English (English→Arabic was cancelled); its main score was BLEU, with COMET reported alongside [8].
- **The only published English→Korean live scores are old and on another scale:** Samsung's wait-k system scored BLEU 10.9–13.4 on TED talks (WMT 2021, in `translating-unfolding-speech.md`). Not comparable: a different test set, BLEU not chrF, and a human reference.
- **The closest modern number is not live:** WMT25's general translation contest ranked English→Korean systems, including speech transcripts made by a recogniser, by learned scores and LLM judges, not chrF; Gemini 2.5 Pro, GPT-4.1 and Claude 4 were all near the top [9].
- Scores measured against different references, on different text, with different scores, are not comparable, so no outside number can say "Voicewell is on par". The honest yardstick is internal: how close A comes to C, and B to C **[inferred]**.

## What this note didn't settle

- How close B can get to C, and what C actually scores against Opus: both need Opus called once, which costs money, so not done here.
- Whether COMET-22 installs cleanly beside the repo's pinned PyTorch: not tried; only worth trying if chrF ever disagrees with a Korean reader.

## Sources

1. Lavie et al., "Findings of the WMT25 Shared Task on Automated Translation Evaluation Systems: Linguistic Diversity is Challenging and References Still Help", WMT 2025; abstract, §3.2, §4.2, Table 4, Table 19. https://aclanthology.org/2025.wmt-1.24
2. Anthropic, "Pricing", read 5 December 2026. https://platform.claude.com/docs/en/about-claude/pricing
3. Hugging Face model pages, file sizes and licences read through the Hub API on 5 December 2026: https://huggingface.co/Unbabel/wmt22-comet-da, https://huggingface.co/Unbabel/XCOMET-XL, https://huggingface.co/Unbabel/wmt22-cometkiwi-da, https://huggingface.co/google/metricx-24-hybrid-large-v2p6, https://huggingface.co/google/metricx-24-hybrid-xl-v2p6, https://huggingface.co/google/metricx-24-hybrid-xxl-v2p6
4. Freitag, Grangier and Caswell, "BLEU might be Guilty but References are not Innocent", EMNLP 2020. https://arxiv.org/abs/2004.06063
5. Xu, Agrawal, Zouhar, Freitag and Deutsch, "When LLMs Benchmark Themselves: Deconstructing Self-Bias in Automated Evaluation", arXiv 2509.26600, 2025–2026. https://arxiv.org/abs/2509.26600
6. Panickssery, Bowman and Feng, "LLM Evaluators Recognize and Favor Their Own Generations", NeurIPS 2024. https://arxiv.org/abs/2404.13076
7. Doi et al., "Simul-COMET", Findings of ACL 2026, and Doi et al., IWSLT 2024, as summarised in `translating-unfolding-speech.md` [24][25].
8. IWSLT 2025, "Simultaneous track" page. https://iwslt.org/2025/simultaneous
9. Kocmi et al., "Preliminary Ranking of WMT25 General Machine Translation Systems", arXiv 2508.14909, English→Korean table. https://arxiv.org/abs/2508.14909
