# Discriminative training of VBx diarization

- **Authors, year:** Dominik Klement, Mireia Diez, Federico Landini, Lukáš Burget, Anna Silnova, Marc Delcroix, Naohiro Tawara, 2023
- **Link:** <https://arxiv.org/abs/2310.02732>
- **Local copy:** [discriminative-vbx-klement-2023.pdf](discriminative-vbx-klement-2023.pdf)
- **Theme:** VBx/HMM smoothing
- **Read in full:** yes, 18 Dec 2026

## What they did

Learns VBx's dials (Fa, Fb, Ploop and a smoothing value) by gradient descent on labelled development data, instead of grid search.

## Key numbers

- Ploop converged to 0 whatever it started at; fixing it at 0 did not significantly hurt, so all their runs drop the "people keep talking" belief (the model becomes a plain mixture, several times faster).
- DER learned (with their new EDE loss; plain cross-entropy was worse) vs grid-searched: DIHARD II 18.76 vs 18.55; CALLHOME 13.48 vs 13.53; AMI 20.91 vs 20.84. Also refining the PLDA model: AMI 18.99.

## Live or offline

Not discussed.

## What it means for Voicewell

Two lessons. Dials can be learned from labelled Clips about as well as tuned by hand, which matches our choice to learn Coefficients. And on voiceprints from fixed windows, with no turn-marker in front, the learned "people keep talking" chance went to zero.

## Not verified

Learning rates still had to be hand-tuned per dial (Fa is very sensitive).
