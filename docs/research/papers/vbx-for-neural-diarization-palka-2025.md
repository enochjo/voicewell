# VBx for end-to-end neural and clustering-based diarization

- **Authors, year:** Petr Pálka, Jiangyu Han, Marc Delcroix, Naohiro Tawara, Lukáš Burget, 2025
- **Link:** <https://arxiv.org/abs/2510.19572>
- **Local copy:** [vbx-for-neural-diarization-palka-2025.pdf](vbx-for-neural-diarization-palka-2025.pdf)
- **Theme:** VBx/HMM smoothing
- **Read in full:** yes, 18 Dec 2026

## What they did

The setup closest to ours: a neural diarizer (DiariZen) gives up to 4 local speakers per window, each local speaker gets one voiceprint per window, from its segments in that window joined together, from WeSpeaker ResNet34 (the voiceprint model we use), and the local speakers are linked into global speakers by clustering. They found voiceprints from short segments form a spurious extra cluster made almost entirely of short-segment voiceprints. Their fix: leave voiceprints from segments shorter than a filter E (1.6 s in the main table; 2 s and 4 s also tried) out of clustering and assign them afterwards, with one-to-one matching so two local speakers in one window can't become the same global speaker. Ploop is set to 0 as a simplification, since a local speaker's joined segments have no time order; it was not tested.

## Key numbers

- Across 8 public datasets (Table 2), macro-averaged DER 14.5% → 13.0% and mean speaker-count error 0.78 → 0.38, from pyannote's clustering (with its faulty one-to-one step) to filtered, constrained VBx. That gain combines three changes: VBx clustering, the filter and a corrected one-to-one rule. Ablations: without the filter 13.9; without the one-to-one rule 13.4; filtered agglomerative clustering 13.8 (0.49).
- On AMI, AISHELL-4 and AliMeeting with 8 s windows (Table 1), the corrected one-to-one rule without the short-segment filter made things worse: 14.8 → 15.9; the 2 s filter brought it to 14.3 (14.2 with VBx).
- One setting for all test sets, tuned on the same datasets' development sets, with a diarizer trained on their training sets.

## Live or offline

Offline.

## What it means for Voicewell

This looks like our failure: 91% of our extra Voices start from Turns under 1 s (they show it on one recording, without a frequency). The fix that worked for them is to build people only from long speech and attach short speech afterwards. Their "local speaker" is our Diarizer's slot on one Phone (ADR 186).

## Not verified

Their Fa and Fb values are not stated. Corrected here: an earlier summary gave the average as 13.9 → 13.0; the table says 14.5 → 13.0.
