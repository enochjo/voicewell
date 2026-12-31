# 232. Whoever sets up chooses the Precision

`src/voicewell/own_machine/command.py` offers every Precision built for a machine, and says nothing of whether it fits. `src/voicewell/shared/speech_models.py` lists them.

**An NVIDIA card** has half precision and 8 bits. 8 bits took the 300M pair from 6.2 GB to 4.0, with the same words for three clips.

**A Mac** has half precision, 8 bits and 4 bits. We tried the 300M pair on an M1 with 8 GB: two clips, three times each in real time, and 53 sentences once.

| Precision | Settles late, median | Most memory | Swapped out | Letters wrong, of 3245 |
| --- | --- | --- | --- | --- |
| half | 2.3 to 3.0 s | 5.3 GB | 0.9 to 3.1 GB | 113 |
| 8 bits | 2.0 to 2.2 s | 3.9 GB | none | 121 |
| 4 bits | 1.8 s | 3.1 GB | none | 119 |

4 bits played one clip once. With both encoders left in 8 bits it took 3.4 GB and got 127 letters wrong, so a mix gains nothing.

So the first Enter on a Mac takes 8 bits. The gain in words from half is too small to tell from chance on that Mac, and one with more memory may not swap. Larger Sizes aren't measured there.

NVIDIA's 8-bit layer is ours. We rejected:

- **torchao**, which must keep step with PyTorch.
- **optimum-quanto**, last released in March 2025.
- **PyTorch's hidden 8-bit multiplication**, which doesn't work on NVIDIA.
