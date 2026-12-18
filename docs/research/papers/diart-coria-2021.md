# Overlap-aware low-latency online speaker diarization based on end-to-end local segmentation (diart)

- **Authors, year:** Juan M. Coria, Hervé Bredin, Sahar Ghannay, Sophie Rosset, 2021
- **Link:** <https://arxiv.org/abs/2109.06483>
- **Local copy:** [diart-coria-2021.pdf](diart-coria-2021.pdf)
- **Theme:** live diarization and label revision
- **Read in full:** yes, 18 Dec 2026

## What they did

Every 500 ms it diarizes the last 5 s locally, then maps its local speakers to global ones, with a rule that two local speakers can't become one person. A new global speaker is made when every known one is farther than a threshold. Turns shorter than a minimum don't update a speaker's voice profile.

## Key numbers

- DER at 5 s latency: DIHARD III 25.0, AMI 27.5, VoxConverse 16.8. Cutting latency to 0.5 s raises only confusion errors.
- Confusion is 100–160% higher than offline; the gap nearly closes after about 5 minutes as voice profiles mature.

## Live or offline

Yes; no option to correct a label afterwards.

## What it means for Voicewell

The source of the term "local speaker" (ADR 184 and the glossary). Short turns must not shape a person's voice.

## Not verified

The offline reference numbers didn't extract cleanly.
