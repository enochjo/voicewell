# pyctcdecode on only the 16 kept guesses: does it work, and on what licences and sizes?

Facts for the word-statistics map (issue #93), answering issue #94. Gathered on 2026-11-29 from pyctcdecode's own source code (version 0.5.0 from PyPI and the `main` branch on GitHub), its GitHub issues and pull requests, KenLM's repository and site, openslr.org/11, the FineWeb dataset card, torchaudio 2.8.0's source, and small experiments on the owner's Mac (Apple M1, 8 cores, Python 3.12). Each fact is marked **verified** (with its source or the experiment) or **inferred** (a judgement drawn from verified facts).

## Conclusion

Yes. pyctcdecode decodes from just the 16 kept guesses per moment, and the result is the same as decoding the whole table: on 5 minutes of real AMI speech it gave the same words in 59 of 60 decodes. It does not need scores that add up to one. It needs **log scores** (or the speech model's raw scores) with "minus infinity" for everything not kept. Plain probabilities with zeros elsewhere silently turn it back into today's no-statistics decoding. The speech model's 10,288-letter alphabet works once one label is changed: the model's "blank" (the "nothing said here" symbol) is token 0, `<s>`, and pyctcdecode would otherwise take `<pad>` for it. It is fast enough. Beam width 50 takes about 28 ms of one Mac core per 4 s of speech. At that rate 8 Phones every 2 s beat use well under one CPU core, even when the whole open line is decoded again at each beat. The licences allow a paid product: pyctcdecode is Apache 2.0, KenLM is LGPL 2.1 (fine for a library we call and don't change), the LibriSpeech word statistics are public domain, and FineWeb is ODC-By with Common Crawl's terms of use. The word-statistics file loads in under 1.5 s even in its slow text form. Two things need a decision in the test's design. First, the pinned pyctcdecode caps NumPy below 2, and our lock file pins NumPy 2.5.5. It runs fine on 2.5.5, so the fix is a one-line override or a vendored copy. Second, KenLM's Python package ships no ready-built copies, so a GPU would spend about 30 s building it at every start, unless we keep a ready-built copy or vendor around it. Hotword boosting (Favoured words) works but is crude, and has one known bug that matters for our alphabet.

## 1. Does it give sensible results from only the 16 kept guesses, and does it need scores that sum to one?

**How pyctcdecode reads the table (verified, `pyctcdecode/decoder.py` 0.5.0, `decode_beams` lines 590–595 and `_decode_logits` lines 415–417):**

- If every row of the table adds up to about one, it treats the numbers as probabilities and takes their logarithm. Otherwise it treats them as raw scores and applies a "log-softmax" itself. This turns any row into log probabilities over whatever has a finite score. So scores do **not** need to sum to one, and "minus infinity" for the unkept tokens is handled cleanly. Those tokens get probability zero, and the 16 kept ones are rescaled to share all of it.
- At each moment it only tries tokens whose log probability is at least −5 (the `token_min_logp` default), plus the single best one. So it never looks at more than a handful of tokens per moment anyway.

**Experiment (verified).** I couldn't run the 3B speech model on the Mac. So I ran its little sibling, `hf-audio/omniasr-ctc-300m-v2`, whose 10,288-token vocabulary is identical, token for token, to the 3B model's (checked). It heard thirty 10 s windows of AMI meeting ES2002b, Headset-0: 14,970 moments at 50 moments per second. I then decoded each window with the full table and with only the top 16 kept, using the LibriSpeech pruned 3-gram (section 5):

| Measure | Result |
|---|---|
| Moments where the 17th guess clears pyctcdecode's −5 floor (so cutting to 16 could matter) | 0.04% |
| Moments where the 9th guess clears it | 3.2% |
| Probability left outside the top 16 (median moment) | 0.03% |
| Identical words, full table against top 16 (beam 10 and 100, 30 windows) | 59 of 60 |
| Error rate, full table against top 16 (beam 50, with and without word statistics) | identical |

Feeding the 16 as raw scores, as log probabilities from the full softmax, or with a finite floor (−10,000) instead of minus infinity all gave identical results.

**The trap (verified by experiment).** If the 16 kept scores are stored as plain probabilities (between 0 and 1) with 0 for everything else, a row adds up to slightly less than one. pyctcdecode's "about one" check is strict, so it treats them as raw scores and smooths them nearly flat. Only the single best token then clears the −5 floor, and the output becomes exactly today's best-guess-per-moment text, with the word statistics having no effect and no error raised. Probabilities rescaled to sum to one, or log scores, work. **So the score kept beside each guess (spec #92) should be a log score**, for example the log-softmax over the full vocabulary, or else be rescaled before decoding.

**The alphabet (verified, the model's `tokenizer.json` and `config.json` at the pinned revision, and `pyctcdecode/alphabet.py`):**

- 10,288 tokens: `<s>` (0), `<pad>` (1), `</s>` (2), `<unk>` (3), a literal space `" "` (4), then single characters. No token starts with `▁`, so pyctcdecode treats it as a plain letter alphabet with `" "` as the word break. That is exactly the case it was built for.
- **The CTC blank is token 0, `<s>`** (the model's `blank_token_id` is 0, confirmed by the 300M model, which outputs `<s>` on 99.8% of the moments of a silent stretch). pyctcdecode recognises a blank only by the names `<pad>`, `[pad]` or `_`, or an empty label. Given the labels unchanged, it would take `<pad>` for the blank and treat `<s>` as a two-letter "word". **The labels handed to pyctcdecode must set token 0 to `""` and rename `<pad>`** (verified working in the experiment). `<unk>` is mapped to pyctcdecode's own unknown sign automatically.
- Today's listener (`src/voicewell/hearing/listener/adapter.py`) turns each guess into its spelling and merges the special tokens into one "" entry. For the decoder, the kept guesses must still say which token each score belongs to, or at least keep the blank's own score (**inferred**).
- The speech model writes lowercase letters and apostrophes, while the LibriSpeech word statistics are all UPPERCASE. Lowercasing the word-statistics file is a one-line text change and worked (verified). Hotwords must be lowercase too.

**Caveat (inferred).** The 300M model on a headset that also picks up the other speakers is a noisy test, so its error rates are high and aren't a judgement on word statistics. That judgement is the throwaway test's job. The 3B model is surer of itself than the 300M model, so even fewer moments would have useful guesses past the 16th.

## 2. Does pinned pyctcdecode install and run on Python 3.12 with KenLM, on macOS arm64 and Linux? What would vendoring involve?

- **pyctcdecode 0.5.0 installs and runs on Python 3.12 on macOS arm64** (verified, experiment with `uv`). It is pure Python, 1,582 lines in 5 files, and needs only NumPy and pygtrie (Apache 2.0) at run time. Its package metadata also lists `hypothesis`, which it never imports (verified, source).
- **It clashes with our lock file.** pyctcdecode 0.5.0 (and `main`) requires `numpy<2.0.0`, and our lock pins `numpy==2.5.5` (verified, its metadata and our `pyproject.toml`). It ran correctly on NumPy 2.5.5 when installed without its stated limits (verified, every experiment above ran that way). Upstream's open issue #119 asks for NumPy 2. Its two open pull requests, #116 and #118, change only that one line, and #118 says the tests pass on Python 3.12 (verified). The fix on our side is either uv's `override-dependencies` setting or a vendored copy (**inferred**).
- **KenLM's Python package has no ready-built copies.** PyPI has only the source of `kenlm` 0.3.0 (April 2025, verified), so every install compiles it. That took **28 s on the M1** (verified, timed with no cache). It needs a C++ compiler, so on a GPU it would add roughly half a minute to every start unless we build it once and keep the result (**inferred**; ADR 130 installs at each start). Not tried on Linux. It is a routine C++ build and the RunPod PyTorch template normally carries a compiler, but this is **inferred**, not measured.
- **Release state (verified, GitHub):** the last release is 0.5.0 (20 Jan 2023), and the last commit on `main` is 12 Apr 2023 (`afecb676`). The repository isn't archived but is inactive. It has 32 open issues, and fixes posted in 2026 (#121, #123) are unreviewed.
- **What vendoring involves (inferred from the above):** copy the 5 files into the repo with Apache 2.0's licence and notice, drop the NumPy cap, and optionally apply the fixes for #120 (section 3) and #122. It could also take `main`'s unreleased `partial_decode_beams`, which carries the search on from where the last beat stopped instead of starting over (verified present on `main`, not in 0.5.0). pygtrie stays a dependency or is copied too. KenLM stays a compiled dependency either way.

## 3. How does Favoured-word (hotword) boosting work, and are there known problems?

**How it works (verified, `pyctcdecode/language_model.py`, `HotwordScorer`):**

- You pass a list of words and a weight (default 10) with each decode. Phrases are split into single words, and each word is boosted on its own.
- Whenever a candidate text contains a whole favoured word, it earns `weight × number of matches`. While a word is still being spelled, a prefix of a favoured word earns part of that weight, in proportion to how much of the shortest matching favoured word is spelled so far.
- The boost is added to the word-statistics score, so it can only pick between spellings the speech model already offers. It cannot propose a letter the speech model didn't guess above the −5 floor. The maintainer says so in issue #18. With only 16 guesses kept this changes nothing, because that floor already cuts below 16 almost always (section 1).
- Matching is exact and case-sensitive, so names must be given lowercase, spelt as the speech model would spell them.
- A favoured word missing from the word statistics still takes the "unknown word" penalty (−10 by default). The default boost of +10 roughly cancels it, which is why the defaults line up (**inferred** from the code).

**Known problems:**

- **Slower with many hotwords (verified, issue #109, open):** one user reports 2 s with none, 23 s with 100, and 45 s with 200, because each word is a regular-expression search on every candidate. With 8 hotwords I measured no slowdown (section 4). A Group's names are a handful, so this shouldn't bite (**inferred**).
- **Prefix boosting can push the wrong word (verified by experiment, consistent with issue #18):** with "teletext" favoured at weight 10, "telly text only to lips" became "telly textile to lips". The partial boost for "te…" helped a different word through, and "teletext" itself never appeared because the speech model split it with a space. Weight needs tuning on the Bench.
- **Bug that matters for our alphabet (verified, issue #120, open, fix in unmerged PR #121):** with a letter alphabet that uses `" "` as the word break, a candidate that ends on a space is scored at the end as if it had an extra unknown word, costing about 12 points. So two candidates with the same text can be ranked differently depending on how they end. The reporter offers the fix in a fork (`ddri/pyctcdecode@v0.5.0-fix1`). Vendoring could take the 3-line fix (**inferred**).
- Maintainers suggest hotwords for "a small number of more targeted words" and retraining the word statistics for large vocabularies (verified, issue #61).

## 4. How fast is it per stream?

**Measured (verified, experiment).** One M1 core, the 300M model's real scores cut to the top 16, LibriSpeech pruned 3-gram (3e-7), 60 pieces of 4 s (200 moments each):

| Beam width | No hotwords | 8 hotwords |
|---|---|---|
| 10 | 14 ms per 4 s | 14 ms |
| 50 | 28 ms per 4 s | 30 ms |
| 100 | 43–44 ms per 4 s | 45 ms |

The time grows in step with the length decoded (verified in code: one pass per moment).

**What that means for 8 Phones every 2 s beat (inferred):**

- If each beat decodes the whole open line again from the start, a 10 s line at beam 50 costs about 70 ms per Phone. 8 Phones then take about 0.56 s per 2 s beat, about 28% of one core. A 20 s line takes about 56% of one core.
- With `main`'s `partial_decode_beams`, each beat decodes only its new 2 s, about 14 ms per Phone, and 8 Phones take about 6% of one core.
- A rented server's cores may be slower than the M1's, perhaps up to twice. Even then, the worst case above stays around one core of the ~5 on a GPU machine.
- pyctcdecode is plain Python, so one process decodes one Phone at a time (Python runs one thread of its code at a time). That is fine at these numbers, but it shares that core with the rest of the Session app's Python work. The map's "measured, not assumed" still stands for the real GPU machine.

For comparison (verified, experiment), torchaudio's C++ decoder on the same tables (section 7) took 3.7 / 11.6 / 22.6 ms per 4 s at beam 10 / 50 / 100, about 2 to 4 times faster.

## 5. The LibriSpeech pruned English word statistics: licence and paid use

- **openslr.org/11 states "License: Public domain"** for the resource (verified, page text). The files: `3-gram.pruned.3e-7.arpa.gz` (13.6 MB download, 200,003 words, 1.36 M word pairs, 0.34 M word triples) and `3-gram.pruned.1e-7.arpa.gz` (34.1 MB, 200,003 words, 2.45 M pairs, 1.13 M triples) (verified, downloaded and read the headers). The training text is about 14,500 public-domain books.
- Public domain means no conditions, so **use in a paid product is allowed**, with no attribution required (**inferred**; the page gives no further terms). Crediting LibriSpeech anyway is courteous.
- Fitness: it is all uppercase book English, so it needs lowercasing (section 1). Books are a different style from meeting talk, which is why the map plans its own FineWeb model if the test shows a gain (**inferred**).

## 6. Size of a pruned word-statistics file from FineWeb English, and how fast KenLM loads it

- **FineWeb's licence (verified, dataset card):** "Open Data Commons Attribution License (ODC-By) v1.0. The use of this dataset is also subject to CommonCrawl's Terms of Use." That allows commercial use with attribution (**inferred**). It is English-only, with about 15 trillion tokens. Its smallest sample, `sample-10BT`, is about 10 billion tokens (27.6 GB).
- **Size (inferred).** A word-statistics file's size is set by how hard it is pruned, not by how much text it was built from. Pruned to about the same number of entries as the LibriSpeech files (1.5 to 3.8 million), a FineWeb file lands in the same range: about 14 to 34 MB compressed text, likely smaller in KenLM's binary form with quantization. A 10-billion-word sample is plenty to build it. Building it is a one-off job on a big-memory CPU machine, not a GPU.
- **Load time (verified, experiment, M1):** even in its slow text form (ARPA), KenLM loaded the 3e-7 model in 0.3 s and the 1e-7 model in 0.8 s. Building the whole pyctcdecode decoder, which also reads the word list, took 0.6 s and 1.4 s, using 114 MB and 182 MB of memory. KenLM's own pages say the binary form "significantly reduces loading time" (verified, kheafield.com/code/kenlm/structures). I couldn't build a binary here: the pip package lacks the `build_binary` tool. Either way, **loading fits easily within ADR 130's ~10 s.** The bigger costs at start are the 14–34 MB download (a few seconds) and the KenLM compile (section 2) (**inferred**).
- If a binary file is used, pyctcdecode can't read the word list from it and warns that results "might be a lot worse". The word list must then be shipped beside it (verified, `build_ctcdecoder` source).

## 7. Alternatives if pyctcdecode fails

- **torchaudio's `ctc_decoder` (Flashlight's C++ decoder)** (verified, torchaudio 2.8.0 source and experiment): it is in our pinned torchaudio 2.8.0 and is *not* marked for removal (only the CUDA decoder is marked "removed in 2.9"). It needs `flashlight-text` (BSD licence, 0.0.7), which ships ready-built copies for Python 3.12 on macOS arm64 and Linux x86_64 and carries its own KenLM, so no compile (verified, PyPI file list, installed instantly). It takes `beam_size_token=16` natively and was 2 to 4 times faster than pyctcdecode (section 4). The catches: no hotword boosting, and with word statistics it needs a lexicon (word list with spellings). It then outputs only lexicon words, so a Voice name must be added to the lexicon to be heard at all (verified, docstring). Hotwords could be imitated by adding the names to the lexicon, or by a custom word-scoring class in Python, which torchaudio supports (`CTCDecoderLM`) (**inferred**, not tried). Its default weights are untuned: one example decoded to "the issues".
- **Maintained forks of pyctcdecode** (verified, GitHub forks list): none with any following. The most recent, `ddri/pyctcdecode` (Oct 2026, 0 stars), only carries the #120/#122 fixes as a stopgap.
- **NumPy-2 and memory-leak fixes** sit unmerged upstream (PRs #111, #116, #118). Vendoring is the practical way to get them (**inferred**).

## Sources

- pyctcdecode: https://github.com/kensho-technologies/pyctcdecode (source of 0.5.0 from PyPI; `main` at `afecb676`; issues #18, #61, #107, #109, #119, #120; PRs #106, #111, #116, #118, #121, #123)
- KenLM: https://github.com/kpu/kenlm (LICENSE: LGPL 2.1 or later, with a few BSD-style files), https://kheafield.com/code/kenlm/structures/, https://pypi.org/project/kenlm/
- LibriSpeech word statistics: https://www.openslr.org/11/
- FineWeb: https://huggingface.co/datasets/HuggingFaceFW/fineweb (README, Licensing Information)
- torchaudio 2.8.0: `torchaudio/models/decoder/_ctc_decoder.py` and `__init__.py`; flashlight-text: https://pypi.org/project/flashlight-text/
- Speech model vocabulary: `hf-audio/omniasr-ctc-3b-v2` at `e7483763`, `tokenizer.json` and `config.json`
- Experiment audio: AMI ES2002b Headset-0 from the Mac's local copy (`bench/ami/`), reference words from AMI's manual annotations 1.6.2.
