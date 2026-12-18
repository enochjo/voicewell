# Lexical speaker error correction: leveraging language models for speaker diarization error correction

- **Authors, year:** Rohit Paturi, Sundararajan Srinivasan, Xiang Li, 2023 (AWS)
- **Link:** <https://arxiv.org/abs/2306.09313>
- **Local copy:** [lexical-speaker-error-correction-paturi-2023.pdf](lexical-speaker-error-correction-paturi-2023.pdf)
- **Theme:** word-level speaker attribution
- **Read in full:** yes, 18 Dec 2026

## What they did

Most-overlap first pass, then a small RoBERTa-based model reads 30-word sliding windows of words and their speaker labels and fixes labels. It acts only on windows with 2 speakers.

## Key numbers

- 15–30% relative fewer wrong-speaker words; for example Fisher WDER 2.30 → 1.73.

## Live or offline

Not discussed, though a 30-word window fits a delay of a few seconds.

## What it means for Voicewell

A small text-reading corrector helps on 2-person calls. Parked in ADR 184 until the Local-speaker design is built and measured.

## Not verified

The table headers were garbled, so the per-dataset figures are approximate.
