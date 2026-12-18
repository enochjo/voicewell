# Bayesian HMM clustering of x-vector sequences (VBx) in speaker diarization

- **Authors, year:** Federico Landini, Ján Profant, Mireia Diez, Lukáš Burget (Computer Speech & Language vol. 71, cited as 2022; arXiv Dec 2020)
- **Link:** <https://arxiv.org/abs/2012.14952>
- **Local copy:** [vbx-landini-2021.pdf](vbx-landini-2021.pdf)
- **Theme:** VBx/HMM smoothing
- **Read in full:** yes, 18 Dec 2026

## What they did

Voiceprints are taken every 0.25 s from 1.5 s windows. A Bayesian hidden Markov model with one state per speaker re-sorts them. Its self-loop chance (Ploop) is the "people keep talking" belief. A pre-trained PLDA model says how voices vary within and between people. It starts from deliberately over-split clusters (agglomerative clustering at one threshold for all datasets), and its updates push redundant speakers' weight to zero, so it can remove speakers but never add any beyond the start.

## Key numbers

- DER (share of time given wrongly), CALLHOME: 4.42% forgiving, 14.21% counting overlap, 21.77% with no collar; agglomerative clustering alone 8.10% forgiving (17.64% / 25.61% in the other two).
- AMI (beamformed, eval, full): 20.84%. DIHARD II eval: 18.55% (agglomerative alone 23.59%).
- Dials: the starting threshold, one value for all datasets; Fa (how much each voiceprint is trusted), Fb (how many speakers survive) and Ploop, each tuned per dataset. Per the follow-up paper ([discriminative VBx](discriminative-vbx-klement-2023.md)), the tuned Fb was 6 on DIHARD II, 17 on CALLHOME and 64 on AMI; Fa also varied, so the Fa/Fb ratio moved about fivefold, and learned values moved under threefold.

## Live or offline

Offline only: it reads the whole recording forwards and backwards.

## What it means for Voicewell

A "how many people" penalty whose hand-tuned best value moves several-fold between datasets acts like a threshold (our reading, not the paper's), so this method alone would not take dials away. Its useful idea for us is starting over-split and letting evidence remove speakers.

## Not verified

The Ploop values and any sensitivity curves are not stated in arXiv v1.
