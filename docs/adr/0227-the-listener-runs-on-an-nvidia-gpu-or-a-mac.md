# 227. The Listener runs on an NVIDIA GPU or a Mac

Someone at home may have only a Mac. A CPU alone is too slow, and PyTorch on a Mac settled turns about 40 seconds late, so there the arithmetic of all four models is written a second time, in MLX.

Two threads in MLX can crash the program, so on a Mac the Listener takes one step at a time. What it does first is the same as on NVIDIA (ADR 302).

On a Mac the Diarizer listens as often as on NVIDIA and remembers each voice as long, but keeps less of the last moments. On an M1 with four phones recording, remembering it all made captions about a second later.
