"""scripts/bench make-stored-model-outputs: hears, on rented GPUs, the kept Clips of the Test set with no Stored model outputs that
replay for today's models; with `training`, the Training set's too. The only Benchmark command that rents a GPU."""

from voicewell.benchmark.making_stored_model_outputs.on_the_gpu import heard_on_the_gpu
from voicewell.benchmark.making_stored_model_outputs.on_the_mac import MakingStoredModelOutputs, hear_on_gpus
from voicewell.benchmark.making_stored_model_outputs.order import HomeShelfSettings

__all__ = ["MakingStoredModelOutputs", "HomeShelfSettings", "hear_on_gpus", "heard_on_the_gpu"]
