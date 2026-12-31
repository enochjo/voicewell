# 232. Each machine offers the Precisions it gains from

Whoever sets up chooses a Precision. `src/voicewell/own_machine/command.py` holds what each machine is offered, best first.

**An NVIDIA card** offers half precision and 8 bits. 8 bits took the 300M pair from 6.2 GB to 4.0, with the same words for three clips.

**A Mac** offers 8 bits, and 4 bits for the LLM's letters with both encoders in 8. We tried the 300M pair on an M1 with 8 GB: two clips, three times each in real time, and 53 sentences once.

| Precision | Settles late, median | Most memory | Swapped out | Letters wrong, of 3245 |
| --- | --- | --- | --- | --- |
| half | 2.3 to 3.0 s | 5.3 GB | 0.9 to 3.1 GB | 113 |
| 8 bits | 2.0 to 2.2 s | 3.9 GB | none | 121 |
| 4 bits | 2.0 s | 3.3 GB | none | 127 |

So a Mac isn't offered half: it is slower and swaps, for a gain in words too small to tell from chance. 4 bits only saves memory.

Setting up shows the memory a machine must have. On a Mac that counts about 3 GB for macOS and other programs. Larger Sizes there are worked out, not measured.

NVIDIA's 8-bit layer is ours. We rejected torchao, which must keep step with PyTorch; optimum-quanto, last released in March 2025; and PyTorch's hidden 8-bit multiplication, which doesn't work on NVIDIA.
