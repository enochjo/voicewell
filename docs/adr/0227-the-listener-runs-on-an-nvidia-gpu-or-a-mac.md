# 227. The Listener runs on an NVIDIA GPU or a Mac

Someone at home may have only a Mac, so the Listener runs on Apple's GPU too. A CPU is still refused, as too slow. `src/voicewell/session/listener/gpu.py` picks the GPU and holds what differs between the two:

- **CTC's score of some words** has no Apple version in PyTorch 2.8, so that step runs on the CPU.
- **Apple's built-in attention** is reported to look ahead at later letters at half precision, with no error. The models use Transformers' plain attention there.
- **Two threads on Apple's GPU** can crash the program, so all its work runs on one.

The Speech models run at half precision, as always on voicewell.stream, or in 8 bits. There, weights are whole numbers with a scale for each row, turned back as each layer is used. A model is loaded at half precision and then made smaller, so it never takes the memory of its full download. On an NVIDIA GPU, 8 bits took the 300M pair from 6.2 GB to 4.0 at most, and wrote the same words of three clips, one Korean and two English.

That layer is ours, about 20 lines. We rejected torchao, which does the same sum but must keep step with PyTorch; optimum-quanto, last released in March 2025; and both Transformers' Metal quantizing and PyTorch's hidden 8-bit multiplication, as neither works on NVIDIA.

The cost: this hasn't run on a real Mac, so its speed there isn't known.
