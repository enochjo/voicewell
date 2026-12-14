"""scripts/bench hear: hears, on rented GPUs, the kept Test clips with no Recorded hearing that replays for today's
models, the first 15 of each situation, or `every` one; with `fitting`, every Fitting clip too. The only Bench command
that rents a GPU."""

from voicewell.bench.hear.on_the_gpu import heard_on_the_gpu
from voicewell.bench.hear.on_the_mac import GpuHearing, hear_on_gpus

__all__ = ["GpuHearing", "hear_on_gpus", "heard_on_the_gpu"]
