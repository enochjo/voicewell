# Better decoding of the speech model's guesses

Asked by the map to the best live meeting services (#514) in issue #518: what decoding improvements can turn Omnilingual CTC's guesses into better English words, live, and at what cost per Phone? Gathered on 5 December 2026 from published papers and documentation (Sources), and measured on the Mac by replaying the Quick look's 12 Test clips from their Recorded hearings at `1038c28`. No GPU was rented. Each fact is marked **verified** (with its source or the experiment) or **inferred** (a judgement drawn from verified facts).

**Conclusion: better decoding can't win many words, because the right word is rarely among the speech model's guesses in the first place. Decoding only chooses between spellings the speech model already offers (ADR 122). Even a perfect chooser, one that always picks the right word whenever any of the search's 100 or so candidate texts holds it, would show only about 4 more words in 100 in the Typical table (58 to 63 heard right on some Phone). A real chooser gets a fraction of that: about 1 to 2 words in 100. Every cheap lever measured moved words heard by under a point: a 2.5 times bigger word list, a 4 times wider search, and keeping 8 or 16 guesses a moment instead of 3. Even switching word statistics off moved it by under a point. In a Bench Quick look, the bigger word list scored slightly better in all four Scenarios, but only 0.3 points in the Typical table and within a tie everywhere. Most of the 18 misheard words in 100 are misheard by the speech model itself, beyond any decoder's reach. Published gains of 10 to 25% for word statistics on conversational English are for models that start without any. Ours already has them, and the papers' next steps add a few percent more at most. A neural word model scoring the candidates costs about 0.24 s of a Mac core per Phone per beat, about 1.2 cores for 10 Phones, or a few milliseconds of the GPU. That is affordable, but it buys at most the 1 to 2 words above. Two decoding levers still deserve a small spec because they are nearly free: names said in the Group as favoured words, and carrying the last words across into the next window. Neither was measured here. Words lost to the speech model are the job of the model-size ticket and of a correction pass that may write words the model never guessed. The experiment to run first is the one done here, made into a measure the Bench keeps: "heard right on some Phone" and its perfect-chooser ceiling, for any decoder change, from Recorded hearings.**

## What was measured on the Mac

**Setup (verified, experiment).** The Quick look's 12 Test clips were used: 3 each of the Typical table, Talking over each other, the Big table and Short replies. Each one's Recorded hearing was read from the Home shelf. Every Phone's kept guesses at every beat were decoded the way the Transcript decodes a Grid run, keeping the words in the beat's middle stretch. That came to 2,879 Grid runs. An Answer-key word counts as **heard right on some Phone** when the same cleaned word was decoded on any Phone within 1 s of it. This is the measure `docs/research/where-lost-words-go.md` uses for its buckets A and B: words not heard right on any Phone are the "nothing heard" and "misheard on every Phone" words. It ignores who said a word and which Phone was chosen. So it measures decoding alone, as the ceiling the rest of the system works under.

The **perfect chooser** is a word counted as heard when it is in *any* of the candidate texts the search still holds at the end. That is the most a better scorer of those candidates could win. A neural word model rescoring them gets some of this gap, never more.

**Results (verified, experiment), words heard right on some Phone per 100 said:**

| Decoding | Typical table | Talking over each other | Big table | Short replies | Mac core time per Grid run |
|---|---|---|---|---|---|
| Today: LibriSpeech 3-gram (small), weight 0.5, bonus 1.5, 3 guesses, beam 50 | 58.4 | 27.0 | 55.4 | 64.6 | 23 ms |
| No word statistics (weight 0, bonus 0) | 57.9 | 27.6 | 54.3 | 65.3 | 33 ms |
| Bigger word list, LibriSpeech 3-gram pruned 1e-7 (2.5 times the entries) | 58.9 | 27.4 | 55.2 | 64.8 | 26 ms |
| Beam 200 | 58.4 | 27.3 | 55.2 | 64.6 | 69 ms |
| 8 guesses, beam 200 | 58.3 | 27.6 | 55.3 | 64.6 | 107 ms |
| 16 guesses, beam 200 | 58.3 | 27.6 | 55.3 | 64.6 | 121 ms |
| **Perfect chooser** over today's candidates (about 32 per run) | **60.9** | **30.6** | **57.6** | **67.4** | — |
| **Perfect chooser** with 16 guesses and beam 200 (about 105 per run) | **62.6** | **32.7** | **59.0** | **68.5** | — |

Each row decodes about 1,000 to 1,200 Answer-key words per Scenario. A move under a point is a tie.

**What it shows (inferred from the table):**

- **Word statistics hardly changes which words come out right.** On, off, small or bigger, the words heard right move by under a point. When #97 found that word statistics "cut misheard words from 18.2 to 13.7 per 100", the gain was mostly in fewer garbled *extra* words. Those come from tcpWER pairing a garbled word with a said one. This table counts words found, so it doesn't show that. The Bench run below checks that side for the bigger word list.
- **The ceiling is low.** Even a perfect chooser among about 100 candidates per window adds 4.2 (Typical table), 5.7, 3.6 and 3.9 words in 100. For the other 37 or so words in 100 not heard right in the Typical table, the right word is in none of the candidate texts. The speech model wrote something else, or nothing, on every Phone.
- **A wider search is not worth its cost.** Beam 200 costs three times the CPU for nothing. Keeping more than 3 guesses also does nothing, as ADR 122's tuning found.

## The Bench: the bigger word list, before and after

**Setup (verified, experiment).** Two Quick looks were run at `1038c28` on the Mac with `scripts/bench`. "Before" ran today's code. "After" changed only the pinned word list, to LibriSpeech's 3-gram pruned 1e-7, with every dial left as tuned for the small list. The results files are `bench/runs/2026-12-05-013945-…` and `2026-12-05-015322-…`.

| Scenario | Words wrong, before → after | Misheard | Missed | Extra | Wrong person |
|---|---|---|---|---|---|
| Typical table | 50.1 → 49.8 | 9.7 → 8.8 | 29.2 → 29.7 | 12.5 → 12.6 | 17.9 → 17.7 |
| Talking over each other | 81.1 → 79.3 | 14.6 → 15.9 | 52.0 → 49.9 | 15.0 → 13.9 | 26.4 → 24.3 |
| Big table | 61.5 → 60.4 | 8.2 → 8.2 | 35.6 → 35.1 | 17.9 → 17.4 | 30.9 → 29.9 |
| Short replies | 55.8 → 52.3 | 9.9 → 8.7 | 29.3 → 28.3 | 16.5 → 15.2 | 23.0 → 21.5 |

All four Scenarios came out slightly better, by 0.3 to 3.5 points, and Erasure stayed within ADR 100's limit (0.09 to 0.16). But on 3 clips a Scenario, a move of a few points is a tie (ADR 144). Most of the change is in words credited to the wrong person, which word statistics doesn't decide directly; it moves when slightly different words shift where lines break. The Typical table, the one ADR 100 judges, moved 0.3. **Inferred:** the bigger list is a free, small, plausible gain, worth taking with retuned dials. It is not a step toward 40%.

## The levers one by one, with published numbers

### A bigger or meeting-style word list

- **Bigger lists help most when the speech model is weak (verified).** Kaldi's LibriSpeech recipe, a hybrid model and not CTC, uses the same ladder of LibriSpeech word lists. Its WER on test-other goes 14.53 with today's list (`tgsmall`, 3-gram pruned 3e-7), 13.24 with pruned 1e-7 (`tgmed`), 10.96 with the unpruned 3-gram and 10.62 with the 4-gram. That is about 27% fewer errors from the smallest to the largest (Kaldi `egs/librispeech/s5/RESULTS`, `chain_cleaned/tdnn_sp`). On our meeting audio, the step from 3e-7 to 1e-7 moved words heard right by under a point (table above). The unpruned lists are 0.7 to 1.3 GB and weren't tried.
- **Meeting-style lists, published (verified).** In the ESB benchmark, a wav2vec 2.0 CTC model went from no word list to a 5-gram built from each dataset's own training transcripts. Normalised WER changed by: AMI headset 22.8 → 20.6 (−10%), Switchboard 14.1 → 10.6 (−25%), CallHome 25.9 → 20.2 (−22%), CHiME-4 30.7 → 25.7 (−16%), Earnings-22 20.4 → 20.5 (none) (Gandhi, von Platen and Rush 2022, Table 5). On cased, punctuated WER, AMI got worse, 32.0 → 33.1 (Table 2). Likhomanenko et al. 2020 (Table 4) found that a large general web-text 4-gram came within 0.1 points of in-domain lists on every set, CallHome included. A Transformer word model rescoring after it added 0 to 0.7 points.
- **Those gains are measured from no word statistics, not from a small one (inferred).** Ours already has word statistics, and turning them off moves words heard right by under a point. So the 10 to 25% above is not on offer here. The Kaldi ladder suggests a few percent at most for a bigger list.
- **Licences for building one (verified).** AMI's transcripts are CC BY 4.0, which allows paid use with credit, but they are only about 1 million words, and our Test clips come from AMI. A list built from them would partly score itself unless the Test clips' meetings are left out. People's Speech is CC-BY and CC-BY-SA for commercial use. GigaSpeech is non-commercial only. Fisher and Switchboard are LDC-licensed for a fee. FineWeb is ODC-By (`docs/research/word-statistics-decoder-facts.md`). No ready-built, commercially licensed conversational English word list was found.
- **The Omnilingual paper reports no CTC-with-word-statistics numbers (verified).** It reports a language model only for its 7B model, FLEURS-81 CER 5.6 → 5.5 (Omnilingual ASR, 2025, Table 5). So there is no published baseline for our model.

### A neural word model rescoring the candidates

- **Published gains on conversational speech are small (verified).** On top of an n-gram, a Transformer word model gave −8% on LibriSpeech test-other, 3.6 → 3.3 (wav2vec 2.0, Table 10), and 0 to 0.7 points on conversational sets (Likhomanenko et al. 2020, Table 4). In HyPoradise (Chen et al. 2023, Table 2), classic Transformer reranking of 5-best lists took Switchboard only 15.7 → 15.4 (−2%).
- **A large language model rewriting the text does more, because it can write words not in the list (verified).** In the same paper, a fine-tuned LLaMA *generating* corrected text from 5-best lists gave Switchboard 15.7 → 14.1, CHiME-4 11.1 → 6.6 and TED-LIUM 3 8.5 → 4.6. Without fine-tuning, ChatGPT made Whisper slightly worse, 7.37 → 7.71, mostly by dropping words (Ma et al. 2023, Table 2). This is a correction pass, not decoding. It belongs with the correction-pass ticket of #514.
- **Cost (verified, experiment, M1, one core, GPT-2 small, 124M):** 81 ms for 1 candidate of 17 tokens, 236 ms for 10, 1,210 ms for 50. For 10 Phones every 2 s at 10 candidates each, that is about 2.4 s of CPU per 2 s, about 1.2 cores of the roughly 3.5 a session's machine has free (ADR 122). At 50 candidates it is 6 cores, too many. On the GPU, already visited at every beat, 100 short texts are a few milliseconds (**inferred**, not measured). The ceiling is still the perfect chooser's 2.5 to 4 words in 100. A real rescorer gets a fraction of it, judging by the published 0 to 8%.

### Search width and the dials

- **Measured above:** beam 200 and 8 or 16 kept guesses change nothing, at 3 to 5 times the CPU. ADR 122's tuning found the same: beam moved the headline 74.6–75.3% from 10 to 100.
- **Published (verified):** wav2vec 2.0 decoded with beams of 500 to 1,500 for its 4-gram (§4.4). Robust wav2vec 2.0 used beam 50 with LM weight and word score tuned over 100 trials (Hsu et al. 2021, §3.4). Neither paper reports WER against beam width. pyctcdecode's own example uses weight 0.5 and bonus 1.0.
- **A faster decoder (verified):** torchaudio's Flashlight decoder was 2 to 4 times faster on our guesses (`word-statistics-decoder-facts.md`), and PyTorch reports about 10 times less time than pyctcdecode at equal WER. It can only write words in its word list, which ADR 122 rejected. Today's 23 ms per Grid run is about 12% of one core for 10 Phones every 2 s, so speed is not a problem.

### Names said in the Group as favoured words

- **How well it works, published (verified).** Andrusenko et al. 2024 (Table 1) tested a CTC model on 7 h with a 100-phrase list. pyctcdecode's favoured words took the F-score on the listed words from 0.36 to 0.79 and WER from 14.17 to 12.06, but decoding took 10 times as long (18 s to 179 s). Their CTC word spotter reached F-score 0.87 and WER 10.48 at 15 s, and grew only to 26 s with 1,000 phrases (Table 2). NVIDIA's NeMo now recommends GPU boosting and calls the KenLM CPU path "extremely slow".
- **For us (inferred):** a Group's Voice names are a handful of words, and pyctcdecode's slowdown grows with the list, so a few names cost little (`word-statistics-decoder-facts.md` measured no slowdown with 8). But favoured words can only pick spellings the speech model offered, and its prefix boost pushed a wrong word in our earlier test. The win is on names, a few words per meeting, which matter to readers more than their count suggests. AMI Test clips hold few names, so the Bench can hardly measure this. It needs clips with names said, or a small scripted check.

### Carrying context across windows

- **Today each window is decoded alone (verified, ADR 122):** a window's first one or two words get no word context from what came before.
- **Published (verified):** giving a word model the previous sentences cut WER by 1.0 point on AMI and 1.2 on Switchboard (Chetupalli and Ganapathy 2020). A cross-utterance Transformer cut it by 0.9 on AMI (Sun, Zhang and Woodland 2021). Adding the context during the search instead of after it gave −0.7 (dev) and −0.3 (test) on AMI (Flynn and Ragni 2023, from the abstract only).
- **For us (inferred):** seeding each window's word statistics with the last words already shown costs nothing measurable. pyctcdecode keeps the word model's state, and its unreleased `partial_decode_beams` carries on from the last beat. Expect under a point by analogy. It can be tried by replay.

## Cost per Phone, 10 Phones, a beat every 2 s

| Lever | Mac CPU per Grid run | 10 Phones every 2 s | Words in 100 it could win (Typical table) |
|---|---|---|---|
| Today | 23 ms | 12% of a core | — |
| Bigger word list (pruned 1e-7) | 26 ms, plus about 70 MB more memory | 13% of a core | under 1 (measured) |
| Beam 200 | 69 ms | 35% of a core | none (measured) |
| Neural rescoring, GPT-2 small, 10 candidates | about 240 ms more on CPU, or a few ms on the GPU | 1.2 cores, or GPU time | at most 2.5 (perfect chooser, today's candidates) |
| Favoured names | about the same as today with a handful | about the same | a few names per meeting |
| Context across windows | about the same | about the same | under 1 (published, inferred) |

A rented machine's cores may be up to twice as slow as the M1's (`word-statistics-decoder-facts.md`).

## Which experiment to run first

The one already run here, kept as a Bench measure. "Heard right on some Phone" with its perfect-chooser ceiling, replayed from Recorded hearings, tells in about 10 minutes of Mac time whether a decoder change can matter at all, before tuning or a Bench run. It showed that no decoder change can win more than about 4 words in 100 here. So the next spend of effort belongs to the speech model's own hearing: a bigger model or precision (another ticket of #514), and a correction pass that can write words the model never guessed. Among decoding levers, three are worth one small spec together. The bigger word list goes in with its dials retuned, and with the unpruned 3-gram tried beside it, all by replay. Favoured names and context across windows go in for readers more than for the score.

## Limits

- 3 clips per Scenario, about 1,000 words each. Moves under a point are ties.
- "Same cleaned word within 1 s" is this note's own matching, as in `where-lost-words-go.md`. It counts words found and doesn't count extra words. The Bench run covers that side for one change.
- The perfect chooser counts a word if any candidate text has it, even when no single candidate has all the right words at once. So it is generous, a true ceiling.
- The unpruned and 4-gram LibriSpeech lists, and any meeting-style list, weren't built or tried. The bigger list's null result suggests little, but a list in the meetings' own style is not the same test.
- GPT-2's cost was timed on a made-up sentence on the Mac, not on our candidates. Its gain wasn't measured, only bounded.

## Sources

- Baevski et al. 2020, "wav2vec 2.0", https://arxiv.org/abs/2006.11477 (Tables 9, 10; §4.4)
- Gandhi, von Platen and Rush 2022, "ESB: A Benchmark For Multi-Domain End-to-End Speech Recognition", https://arxiv.org/abs/2210.13352 (Tables 2, 5, 7)
- Likhomanenko et al. 2020, "Rethinking Evaluation in ASR: Are Our Models Robust Enough?", https://arxiv.org/abs/2010.11745 (Table 4, §4.6)
- Pratap et al. 2023, "Scaling Speech Technology to 1,000+ Languages" (MMS), https://arxiv.org/abs/2305.13516 (Appendix B)
- Omnilingual ASR, Meta 2025, https://arxiv.org/abs/2511.09690 (Table 5)
- Kaldi LibriSpeech results, https://raw.githubusercontent.com/kaldi-asr/kaldi/master/egs/librispeech/s5/RESULTS
- Chen et al. 2023, "HyPoradise", https://arxiv.org/abs/2309.15701 (Table 2)
- Ma et al. 2023, "Can Generative Large Language Models Perform ASR Error Correction?", https://arxiv.org/abs/2307.04172 (Table 2)
- Hsu et al. 2021, "Robust wav2vec 2.0", https://arxiv.org/abs/2104.01027 (§3.4)
- Andrusenko et al. 2024, "Fast Context-Biasing for CTC and Transducer ASR models with CTC-based Word Spotter", https://arxiv.org/abs/2406.07096 (Tables 1, 2)
- NVIDIA NeMo, language modelling and customization, https://docs.nvidia.com/nemo-framework/user-guide/latest/nemotoolkit/asr/asr_language_modeling_and_customization.html
- Chetupalli and Ganapathy 2020, https://arxiv.org/abs/2008.03517; Sun, Zhang and Woodland 2021, https://arxiv.org/abs/2102.06474; Flynn and Ragni 2023, https://arxiv.org/abs/2306.16903
- PyTorch, "Fast Beam Search Decoding in PyTorch with TorchAudio and Flashlight Text", https://pytorch.org/blog/fast-beam-search-decoding-in-pytorch-with-torchaudio-and-flashlight-text/
- pyctcdecode, https://github.com/kensho-technologies/pyctcdecode
- Licences: AMI https://groups.inf.ed.ac.uk/ami/corpus/license.shtml; People's Speech https://huggingface.co/datasets/MLCommons/peoples_speech; GigaSpeech https://huggingface.co/datasets/speechcolab/gigaspeech; Fisher https://catalog.ldc.upenn.edu/LDC2004T19
- LibriSpeech word lists, https://www.openslr.org/11/

## Appendix: the script

Run from a checkout with the Bench's settings in the environment, as `scripts/bench` hands them over. The first argument is the JSON to write and the second a lowercased ARPA word list. It reads the Transcript's and scorer's private helpers, so it is a measurement, not kept code. The 16-guess run swapped `CONFIGS` for one entry, `(today_list, 0.5, 1.5, 16, 200)`, and used it for the perfect chooser too.

```python
"""How many Answer-key words some Phone decodes right (within 1 s), under several decoder settings, from Recorded
hearings alone; and an oracle: the word is in ANY of the beam's final candidate texts. Writes JSON to argv[1]."""

import json
import math
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

import kenlm
import numpy as np
from pyctcdecode.alphabet import Alphabet
from pyctcdecode.decoder import BeamSearchDecoderCTC
from pyctcdecode.language_model import load_unigram_set_from_arpa

from voicewell.bench import PLAYED_SCENARIOS, SCENARIOS, TEST_CLIP_SET, HearingsShelf, open_test_clip_set
from voicewell.bench.replaying.scoring import _clean_up
from voicewell.bench.settings import HomeShelfSettings, MacBenchFolder
from voicewell.hearing.listener.adapter import GpuListener
from voicewell.hearing.timeline import Beat
from voicewell.settings import read_settings
from voicewell.transcript import TODAYS_DIALS, Transcript
from voicewell.transcript import word_statistics as ws

NEAR = 1.0
BIG = sys.argv[2]
today_list = ws._word_list(ws.WEIGHT, ws.WORD_BONUS)
big_list = ws._WordList(kenlm.Model(BIG), load_unigram_set_from_arpa(BIG), alpha=0.5, beta=1.5, score_boundary=False)

CONFIGS = {
    # name: (word list, weight, bonus, kept, beam)
    "today": (today_list, 0.5, 1.5, 3, 50),
    "no word list": (None, 0, 0, 3, 50),
    "bigger list 1e-7": (big_list, 0.5, 1.5, 3, 50),
    "beam 200": (today_list, 0.5, 1.5, 3, 200),
    "kept 8 beam 200": (today_list, 0.5, 1.5, 8, 200),
}
seconds = defaultdict(float)


def decode(window, allowed, lm, weight, bonus, kept, beam, all_beams=False):
    labels = ["", " "]
    rows = []
    for stretch in window:
        row = {}
        for spelling, score in [g for g in stretch.likeliest if allowed(g.spelling)][:kept]:
            if spelling not in labels:
                labels.append(spelling)
            row[labels.index(spelling)] = score
        rows.append(row or {0: 0.0})
    scores = np.full((len(rows), len(labels)), -math.inf, dtype=np.float32)
    for n, row in enumerate(rows):
        for label, score in row.items():
            scores[n, label] = score
    if lm is not None:
        import copy

        lm = copy.copy(lm)
        lm.alpha, lm.beta = weight, bonus
    decoder = BeamSearchDecoderCTC(Alphabet(labels, False), lm)
    try:
        beams = decoder.decode_beams(scores, beam_width=beam)
    finally:
        decoder.cleanup()
    out = []
    for b in beams if all_beams else beams[:1]:
        for word, (first, after) in b[2]:
            out.append((word, window[first].start, window[max(after - 1, first)].end))
    return out, len(beams)


def main():
    home, bench = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
    shelf = home.shelf()
    opened = open_test_clip_set(SCENARIOS, TEST_CLIP_SET, shelf, bench.local_copies())
    played = {r.scenario for r in PLAYED_SCENARIOS}
    hearings = HearingsShelf(shelf)
    allowed = Transcript(frozenset({"eng_Latn"}), TODAYS_DIALS, ())._in_spoken_scripts
    report = {}
    for scenario, clips in opened.first(3).items():
        if scenario not in played:
            continue
        heard = {name: defaultdict(list) for name in [*CONFIGS, "oracle: any of today's beams"]}
        said_n = 0
        hits = defaultdict(int)
        beam_counts = []
        for clip in clips:
            (kept,) = hearings.kept_of(hearings.way_needed(clip, GpuListener.builds))[:1]
            for k in [h for h in kept.read().beats if h.heard.guesses]:
                beat = Beat(k.beat)
                for name, cfg in CONFIGS.items():
                    t = time.perf_counter()
                    words, _ = decode(k.heard.guesses, allowed, *cfg)
                    seconds[name] += time.perf_counter() - t
                    for text, s, e in words:
                        if beat.middle_from <= s < beat.middle_to:
                            for part in _clean_up(text).split():
                                heard[name][(clip.name, part)].append((s + e) / 2)
                words, nb = decode(k.heard.guesses, allowed, *CONFIGS["today"], all_beams=True)
                beam_counts.append(nb)
                for text, s, e in words:
                    if beat.middle_from <= s < beat.middle_to:
                        for part in _clean_up(text).split():
                            heard["oracle: any of today's beams"][(clip.name, part)].append((s + e) / 2)
            for line in clip.answer_key:
                for w in line.words:
                    for part in _clean_up(w.text).split():
                        said_n += 1
                        at = (w.start_s + w.end_s) / 2
                        for name, by in heard.items():
                            if any(abs(m - at) <= NEAR for m in by.get((clip.name, part), ())):
                                hits[name] += 1
            print(scenario, clip.name, "done", dict(seconds), file=sys.stderr, flush=True)
        report[scenario] = {
            "said": said_n,
            "heard right on some Phone, per 100 said": {n: round(100 * hits[n] / said_n, 1) for n in heard},
            "median beams returned": float(np.median(beam_counts)),
        }
    report["decode seconds, all clips"] = {k: round(v, 1) for k, v in seconds.items()}
    Path(sys.argv[1]).write_text(json.dumps(report, indent=1))


main()
```
