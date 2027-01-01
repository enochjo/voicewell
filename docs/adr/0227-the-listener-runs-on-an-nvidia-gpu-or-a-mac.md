# 227. The Listener runs on an NVIDIA GPU or a Mac

Someone at home may have only a Mac, so the Listener runs there too. A CPU alone is too slow. `src/voicewell/shared/machines.py` says which machines will do. `src/voicewell/session/listener/gpu.py` picks what differs:

- **The Speech models' arithmetic** is PyTorch on NVIDIA and MLX on a Mac, where PyTorch settled turns about 40 seconds late. The rules stand once above both.
- **The Diarizer and voiceprints** use a Mac's processor, and there the Diarizer looks less often and remembers less.
- **Two threads in MLX** can crash the program, so on a Mac the Speech models keep to one.

So that an M1 keeps up with talk without a pause:

- **After a correction the LLM reads 16 letters on**, then twice as many while it agrees.
- **A Phrase settles in short steps**, so live words get in between.

Languages are asked about one after another. The sound is read only once for all, so a batch would save little.

The cost is that on a Mac the Diarizer cuts turns a quarter of a second later, and two arithmetic parts must hear alike. Tests hold them against each other with small made-up models.
