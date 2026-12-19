# Lexical speaker error correction: leveraging language models for speaker diarization error correction

- **Authors, year:** Rohit Paturi, Sundararajan Srinivasan, Xiang Li, 2023 (AWS)
- **Link:** <https://arxiv.org/abs/2306.09313>
- **Local copy:** [lexical-speaker-error-correction-paturi-2023.pdf](lexical-speaker-error-correction-paturi-2023.pdf)
- **Theme:** word-level speaker attribution
- **Read in full:** yes, 18 Dec 2026

## What they did

Most-overlap first pass, then a small RoBERTa-based model reads 30-word sliding windows of words and their speaker labels and fixes labels. It acts only on windows with 2 speakers.

## Key numbers

- 15–30% relative fewer wrong-speaker words, in the paper's words; Table 1 gives about 17–32% for the best model, for example Fisher test WDER 2.26 → 1.53.
- A text-only corrector trained on simulated errors helps less (Fisher 2.26 → 1.63–1.72).

## Live or offline

Not discussed; no latency is given.

## What it means for Voicewell

A trained text-reading corrector helps on mostly 2-person calls. The paper says nothing about words with no turn. Parked in ADR 186 until the Local-speaker design is built and measured.

## Not verified

Nothing flagged. Corrected here: an earlier version gave 2.30 → 1.73 as Fisher; that pair is the RT03-CTS validation column.
