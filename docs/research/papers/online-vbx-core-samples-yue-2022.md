# Online speaker diarization with core samples selection

- **Authors, year:** Yanyan Yue, Jun Du, Mao-Kui He, Yu Ting Yeung, Renyu Wang, 2022 (Interspeech)
- **Link:** <https://www.isca-archive.org/interspeech_2022/yue22b_interspeech.pdf>
- **Local copy:** [online-vbx-core-samples-yue-2022.pdf](online-vbx-core-samples-yue-2022.pdf)
- **Theme:** VBx/HMM smoothing
- **Read in full:** yes, 18 Dec 2026

## What they did

Runs VBx block by block. Each time a new 2 s voiceprint arrives, VBx re-runs on up to 60–120 stored samples (up to 120 kept per speaker, chosen as typical and recent) plus the new one. Local clusters are greedily matched to global speakers; an unmatched cluster becomes a new speaker, with no likeness threshold.

## Key numbers

- DER online (largest block) vs offline, with true speech boundaries given: AMI 19.0 vs 18.3; DIHARD III 19.3 vs 15.7; DIHARD II 23.1 vs 18.6. The authors call the gap on hard data still large.
- 0.2–0.25 s of work on average per 2 s segment on an RTX 3090 GPU, replaying recordings; "acceptable for an online system".
- Dials: block size, the core-sample settings (λ = 0.2, a window of 30) and VBx's own, all tuned on development sets.

## Live or offline

Yes, block by block.

## What it means for Voicewell

Re-sorting a bounded set of stored evidence every second or so fits a live budget on a GPU. It labels only the newest segment, so it doesn't show that renaming past lines is affordable.

## Not verified

Whether past labels are ever revised is not stated.
