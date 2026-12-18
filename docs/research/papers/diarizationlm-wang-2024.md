# DiarizationLM: speaker diarization post-processing with large language models

- **Authors, year:** Quan Wang, Yiling Huang, Guanlong Zhao, Evan Clark, Wei Xia, Hank Liao, 2024 (Google)
- **Link:** <https://arxiv.org/abs/2401.03506>
- **Local copy:** [diarizationlm-wang-2024.pdf](diarizationlm-wang-2024.pdf)
- **Theme:** word-level speaker attribution
- **Read in full:** yes, apart from the appendix and references, 18 Dec 2026

## What they did

Word rule: most time overlap wins; a word with no overlap goes to the speaker of the nearest turn boundary, so no word is dropped. A fine-tuned LLM then rewrites speaker tags; an alignment step keeps the words unchanged.

## Key numbers

- WDER: Fisher 5.32 → 2.37 (−55%); Callhome 7.72 → 4.25 (−45%).
- Zero-shot and one-shot LLMs made it worse (WDER about 6–17).

## Live or offline

Offline; 2-speaker phone calls only.

## What it means for Voicewell

Never dropping a word is standard. Rereading the words to fix names can pay off, but only with a fine-tuned model; an untuned one hurt. Parked in ADR 184.

## Not verified

Nothing flagged.
