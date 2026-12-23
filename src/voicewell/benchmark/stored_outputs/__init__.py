"""Stored model outputs: hearing Clips to keep them on the Home shelf, copying them onto the Mac and replaying them,
with who-spoke-when's hand-offs cached beside; and scripts/bench make-stored-model-outputs, which rents GPUs to hear
the kept Clips of the Test set with no Stored model outputs that replay for today's models, the only Benchmark command
that rents a GPU."""

from voicewell.benchmark.stored_outputs.hand_offs import code_fingerprint, written_whole
from voicewell.benchmark.stored_outputs.on_shelf import StoredModelOutputsOnShelf, hear
from voicewell.benchmark.stored_outputs.on_the_gpu import HomeShelfSettings, heard_on_the_gpu
from voicewell.benchmark.stored_outputs.renting_gpus import MakingStoredModelOutputs, hear_on_gpus

__all__ = [
    "HomeShelfSettings",
    "MakingStoredModelOutputs",
    "StoredModelOutputsOnShelf",
    "code_fingerprint",
    "hear",
    "hear_on_gpus",
    "heard_on_the_gpu",
    "written_whole",
]
