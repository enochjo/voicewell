# Low-latency online speaker diarization with graph-based label generation

- **Authors, year:** Yucong Zhang, Qinjian Lin, Weiqing Wang, Lin Yang, Xuyang Wang, Junjie Wang, Ming Li, 2022 (Odyssey)
- **Link:** <https://arxiv.org/abs/2111.13803>
- **Local copy:** [graph-based-online-diarization-zhang-2022.pdf](graph-based-online-diarization-zhang-2022.pdf)
- **Theme:** live diarization and label revision
- **Read in full:** yes, 18 Dec 2026

## What they did

Clustering resumes from a checkpoint as audio arrives, with a graph-based re-clustering pass on top. Internal labels may change, but a matching step maps them to output labels that "cannot be changed once they are output".

## Key numbers

- DER: VoxConverse eval 6.60 vs 4.68 offline; DIHARD III eval 19.57 vs 16.82 offline. A naive online method: 14.65 / 36.79.

## Live or offline

Yes; latency in seconds not given.

## What it means for Voicewell

Re-clustering behind the scenes while keeping shown labels steady is one way to limit visible name changes.

## Not verified

How new speakers are created is not clearly stated.
