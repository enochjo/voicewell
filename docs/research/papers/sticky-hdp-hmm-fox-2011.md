# A sticky HDP-HMM with application to speaker diarization

- **Authors, year:** Emily B. Fox, Erik B. Sudderth, Michael I. Jordan, Alan S. Willsky, 2011 (Annals of Applied Statistics)
- **Link:** <https://arxiv.org/abs/0905.2592>
- **Local copy:** [sticky-hdp-hmm-fox-2011.pdf](sticky-hdp-hmm-fox-2011.pdf)
- **Theme:** VBx/HMM smoothing
- **Read in full:** yes, 18 Dec 2026

## What they did

Where the "sticky" speaker belief comes from. A Bayesian model that learns how many speakers there are, straight from audio features with no turn-marker in front. Without the sticky term it makes redundant speakers and flips rapidly between them. Stickiness gets a prior (Beta(500, 5)) rather than a fixed value, plus a 500 ms minimum turn length.

## Key numbers

- NIST RT meetings DER: sticky 17.84–19.01% (the lower figure after running one hard meeting 5 times longer) vs 23.91% non-sticky and 18.37% for the best competing system. Ignoring time order entirely: 72.67%.
- Cost: 10 sampling chains × 10,000 iterations per meeting; poor convergence and merged speakers on hard meetings.

## Live or offline

No.

## What it means for Voicewell

Stickiness matters (about 5 points here) when nothing else marks turns; the paper doesn't test it with a turn-marker in front. Our Diarizer already marks them, which is why ADR 186 leaves the belief out.

## Not verified

Nothing flagged.
