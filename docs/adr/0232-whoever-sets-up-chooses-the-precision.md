# 232. Whoever sets up chooses the Precision

On an M1 with 8 GB, the 300M pair in half precision swapped up to 3.1 GB and settled later than in 8 bits. Its gain in words, 113 letters wrong of 3245 against 121, is too small to tell from chance. So a Mac is offered 8 bits first. Larger Sizes aren't measured there.

NVIDIA's 8-bit layer is ours. We rejected:

- **torchao**, which must keep step with PyTorch.
- **optimum-quanto**, last released in March 2025.
- **PyTorch's hidden 8-bit multiplication**, which doesn't work on NVIDIA.
