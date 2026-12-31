# 227. The Listener runs on an NVIDIA GPU or a Mac

Someone at home may have only a Mac, so the Listener runs there too. A CPU alone is too slow. `src/voicewell/shared/machines.py` says which machines will do. `src/voicewell/session/listener/gpu.py` picks what differs:

- **The Speech models' arithmetic** is PyTorch on NVIDIA and MLX on a Mac, where PyTorch settled turns about 40 seconds late. The rules stand once above both.
- **The Diarizer and voiceprints** use a Mac's processor, and there the Diarizer looks less often and remembers less.
- **Two threads in MLX** can crash the program, so on a Mac the Speech models keep to one.

Languages are asked about one after another. The sound is read only once for all, so a batch would save little.

On NVIDIA the Speech models run at half precision or in 8 bits: whole numbers with a scale for each row. That took the 300M pair from 6.2 GB to 4.0, with the same words for three clips. On a Mac, MLX holds the encoders in 8 bits and the LLM's letters in 4, whichever was chosen.

The 8-bit layer is ours. We rejected torchao, which must keep step with PyTorch; optimum-quanto, last released in March 2025; and PyTorch's hidden 8-bit multiplication, which doesn't work on NVIDIA.

The cost: two arithmetic parts must hear alike. Tests hold them against each other with small made-up models.
