"""scripts/bench remake: hears, on rented GPUs, the kept Test clips with no Recorded hearing that replays for today's
models, the first 15 of each situation, or `every` one; with `fitting`, every Fitting clip too. The only Bench command
that rents a GPU."""

from voicewell.bench.remaking.on_the_gpu import heard_on_the_gpu
from voicewell.bench.remaking.on_the_mac import GpuHearing, hear_on_gpus
from voicewell.bench.remaking.order import HomeShelfSettings

__all__ = ["GpuHearing", "HomeShelfSettings", "hear_on_gpus", "heard_on_the_gpu"]
