# 227. The Listener runs on an NVIDIA GPU or a Mac

Someone at home may have only a Mac. A CPU alone is too slow, and PyTorch on a Mac settled turns about 40 seconds late, so there the Speech models' arithmetic is written a second time, in MLX.

Two threads in MLX can crash the program, so on a Mac the Speech models keep to one.
