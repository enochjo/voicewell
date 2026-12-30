# 227. The Listener runs on an NVIDIA GPU or a Mac

Someone at home may have only a Mac, so the Listener runs on Apple's GPU too. A CPU is too slow. `src/voicewell/shared/machines.py` says which machines will do, and others are refused before any download. `src/voicewell/session/listener/gpu.py` holds what differs between the two:

- **CTC's score of some words** has no Apple version in PyTorch 2.8, so that step runs on the CPU.
- **Apple's built-in attention** reportedly looks ahead at later letters at half precision. The models use Transformers' plain attention there.
- **Two threads on Apple's GPU** can crash the program, so all work runs on one.

The Speech models run at half precision, as always on voicewell.stream, or in 8 bits. There, weights are whole numbers with a scale for each row, turned back as each layer is used. A model is loaded at half precision and then made smaller, so it never takes its full download's memory. On a CPU, 8 bits took 2.0 GB for the 300M pair instead of 3.9, and wrote the same English and Korean.

That layer is ours, about 20 lines. We rejected torchao, which does the same sum but must keep step with PyTorch; optimum-quanto, unreleased since March 2025; and both Transformers' Metal quantizing and PyTorch's hidden 8-bit multiplication, as neither works on NVIDIA.

The cost: this hasn't run on a real Mac, so its speed is unknown.
