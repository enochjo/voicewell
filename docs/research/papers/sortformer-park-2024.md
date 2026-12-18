# Sortformer: a novel approach for permutation-resolved speaker supervision in speech-to-text systems

- **Authors, year:** Taejin Park, Ivan Medennikov, Kunal Dhawan, Weiqing Wang, et al., 2024 (NVIDIA)
- **Link:** <https://arxiv.org/abs/2409.06656>
- **Local copy:** [sortformer-park-2024.pdf](sortformer-park-2024.pdf)
- **Theme:** word-level speaker attribution
- **Read in full:** yes, apart from the appendix and references, 18 Dec 2026

## What they did

The diarizer's per-frame chances for up to 4 speakers, in order of first speaking, are added into the speech model's internal signal, so the speech model writes speaker tokens itself.

## Key numbers

- cpWER (word error where words must be on the right speaker): AMI 32.94 → 28.17; CH109 24.80 → 22.22. The 1.1B model with adapters: 26.71 / 21.45.

## Live or offline

Offline; streaming listed as future work.

## What it means for Voicewell

It needs the speech model fine-tuned or given trained adapters. Our Omnilingual model covers every Group language and can't take this in. The idea of speakers ordered by first arrival is what our Diarizer's slots are.

## Not verified

Nothing flagged.
