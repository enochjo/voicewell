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
- These are the best setup (PaLM 2-S); other fine-tunes did less (Fisher 5.32 → 3.94), and Llama fine-tunes made Callhome worse (8.02, 12.27).
- Zero-shot and one-shot LLMs made it worse (WDER about 6–17).
- Appendix: plain fine-tuning on a mix with meetings made 4-speaker AMI worse (15.68 → 17.61); a modified training method got 14.89.
- Another paper ([identity refinement](llm-identity-refinement-chen-2025.md)) found it much worse out of domain.

## Live or offline

Not stated; no latency given. Main results are 2-speaker phone calls.

## What it means for Voicewell

Its word rule never drops a word. Rereading the words to fix names can pay off, but only with a well fine-tuned model, and mainly on 2-person calls; an untuned one hurt, and some fine-tunes did too. Parked in ADR 184.

## Not verified

Nothing flagged.
