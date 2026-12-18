# BEARING: who is talking to whom? Grounding acoustic direction in vision for online multi-party conversation

- **Authors, year:** Nader Lobandi, Lombe Chileshe, Mohammad Mehdi Hosseini, Mohammad H. Mahoor, 2026
- **Link:** <https://arxiv.org/abs/2611.31735>
- **Local copy:** [bearing-lobandi-2026.pdf](bearing-lobandi-2026.pdf)
- **Theme:** live diarization and label revision
- **Read in full:** yes, apart from the limitations appendix, 18 Dec 2026

## What they did

A microphone array's sound direction is matched to faces on camera; an online registry creates and merges identities without enrollment. It never rewrites a committed label, but measures what revision would buy.

## Key numbers

- Later evidence breaks only about 5% (AMI) and 3% (VoxConverse) of correct labels.
- The longest online horizon removes 15.0% / 5.2% of committed errors; offline re-clustering removes 41.0% / 72.3%. In their words, revision is "safe but saturates within seconds".
- Look-ahead with diart: AMI 31.0% at 0.5 s to 26.5% at 5 s, against 18.8% offline; VoxConverse 27.5% to 26.1%, against 7.6% offline.

## Live or offline

Yes; the registry is unreliable for roughly the first 1–2 minutes.

## What it means for Voicewell

Short look-ahead buys little; whole-session re-sorting is what fixes confusion. This is why ADR 184 has no fixed window and lets names change whenever evidence changes.

## Not verified

The cold-start minute figures had extraction errors in the text.
