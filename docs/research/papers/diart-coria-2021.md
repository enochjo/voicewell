# Overlap-aware low-latency online speaker diarization based on end-to-end local segmentation (diart)

- **Authors, year:** Juan M. Coria, Hervé Bredin, Sahar Ghannay, Sophie Rosset, 2021
- **Link:** <https://arxiv.org/abs/2109.06483>
- **Local copy:** [diart-coria-2021.pdf](diart-coria-2021.pdf)
- **Theme:** live diarization and label revision
- **Read in full:** yes, 18 Dec 2026

## What they did

Every 500 ms it diarizes the last 5 s locally, then maps its local speakers to global ones, with a rule that two local speakers can't become one person. A new global speaker is made when the local speaker is farther than a threshold from the global speaker it was matched to. A local speaker with too little speech in the 5 s window doesn't update a voice profile; making a new speaker has no such minimum.

## Key numbers

- DER at 5 s latency: DIHARD III 25.0, AMI 27.5, VoxConverse 16.8. Cutting latency to 0.5 s raises DER by 4.6–6.6 points (DIHARD III 29.6, AMI 34.1, VoxConverse 22.2); the text blames confusion, but its figure shows false alarms rising too (AMI 5.0 → 8.1).
- Offline VBx for reference: DIHARD III 22.3 / 19.3, AMI 24.1 / 19.9 (without / with overlap-aware resegmentation), VoxConverse 11.1.
- Confusion is 100–160% higher than offline; the gap nearly closes after about 5 minutes as voice profiles mature.

## Live or offline

Yes; no option to correct a label afterwards.

## What it means for Voicewell

The source of the term "local speaker" (ADR 184 and the glossary). Little speech must not shape a person's voice, though here it can still start a new person.

## Not verified

The value of the update minimum is tuned per dataset and not stated.
