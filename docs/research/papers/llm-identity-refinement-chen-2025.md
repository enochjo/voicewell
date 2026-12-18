# From who said what to who they are: modular training-free identity-aware LLM refinement of speaker diarization

- **Authors, year:** Yu-Wen Chen, William Ho, Maxim Topaz, Julia Hirschberg, Zoran Kostic, 2025
- **Link:** <https://arxiv.org/abs/2509.15082>
- **Local copy:** [llm-identity-refinement-chen-2025.pdf](llm-identity-refinement-chen-2025.pdf)
- **Theme:** word-level speaker attribution
- **Read in full:** yes, 18 Dec 2026

## What they did

Sortformer or pyannote diarization, Parakeet word timings, TitaNet voiceprints. A word goes to the turn containing its start; words with no turn become "Unknown" segments, re-transcribed and kept only if at least 90% alike; an Unknown segment is also skipped when the LLM isn't confident. So orphan words are sometimes rescued and sometimes dropped. Low-confidence segments are rechecked against their 10 nearest voiceprints and an LLM's label by majority vote, and an LLM reading the whole transcript merges labels it is sure are one person.

## Key numbers

- DER on 10 clinic recordings: 23.05 → 16.19 with GPT, mostly from identity merging (16.61 with that alone).
- AMI: Sortformer 27.12 → 24.51; with pyannote and Qwen-8B it got worse (20.69 vs 18.92).

## Live or offline

Offline; no latency given.

## What it means for Voicewell

Words with no turn can be kept, but here only if they pass checks; the rest are dropped. Merging labels by meaning targets one person split in many, but the evidence is thin (10 recordings, no significance tests).

## Not verified

Nothing flagged.
