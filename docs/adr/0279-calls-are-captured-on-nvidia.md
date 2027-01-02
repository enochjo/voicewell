# 279. Calls of the speech models are captured on NVIDIA

Settling one Phrase launched thousands of tiny GPU programs from Python, and a slow CPU held back the GPU. So each call is captured while the models load, then launched as one. PyTorch gets one CPU thread, as it only launches.

Sounds have ten captured sizes, up to the longest Phrase, and texts four. Three rows cost little more than one. A longer text runs uncaptured, only slower.

All captured calls share one memory, or each would fill its own, so only one runs at a time.

A Mac takes one row at a time, uncaptured. Several are untried there.

Tried and dropped:

- **torch.compile** took 4 to 47 s to warm up, and launched no cheaper.
- **Phones sharing calls that tell who talks** made one Room worse, from 10.9% to 16.8% letters wrong, or gained nothing.
