# 62. Python 3.12 everywhere, held there by RunPod's template

**Status:** Fixed by the owner (ADR 61). Supersedes ADR 57, and ADR 35's line that the pin moves only with the speech model's library.

Every part of the app off the Phone runs on Python 3.12, the GPU, the Front desk and the owner's Mac alike, with PyTorch pinned to 2.8.0. One tool installs Python and every library, pinned exactly in one lock file. Each program installs only its own groups of libraries from that file: the Front desk installs no machine-learning library (ADR 42), and a GPU names PyTorch's CUDA build, where the Full checks take its CPU-only build.

Python and PyTorch are held at the versions RunPod's template carries (`runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404`, ADR 35). A GPU then keeps the template's own PyTorch and its CUDA libraries instead of downloading them again: on a real GPU that install took 4 s, against 44 s for a fresh environment (`docs/research/gpu-start-times.md`). Nothing else holds them there. Both of the GPU listener's models, the speech model (ADR 37) and the Diarizer (ADR 18), load through one library that accepts these versions.

We chose one version for every program because the Session app and the Front desk share code, such as the Phone link's definitions, the Front desk asks and the clock. One version keeps one setup to learn and nothing that breaks on one side only. Everything moves to a newer Python or PyTorch together, in one change with a newer RunPod template, and the Bench's Recorded hearings are remade then to see whether hearing changed (ADR 35).

ADR 57 gave a different reason: that the speech model's library, Meta's `omnilingual-asr`, publishes only up to Python 3.12 and sets the PyTorch pin. Installing both models on a real GPU found that library can't share a lock file with a `transformers` able to load the pinned models, and can't load the pinned build, which is published in `transformers` form. It was dropped, and its limit went with it. The versions didn't change; only the reason did.

## Considered options

- **A newer Python for the Front desk, which runs no models.** Rejected. Shared code would have to work on two versions, and a difference would surface only on one side.
- **A newer Python or PyTorch than the template carries, now that no model holds them back.** Rejected. A GPU would download its own PyTorch and CUDA libraries on every start, about 40 s more, for nothing the listener is shown to need.
