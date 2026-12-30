import os
import subprocess

from voicewell.own_machine.hardware import AppleSilicon, Gpu, NoGpu, NvidiaCard
from voicewell.shared.machines import NEEDS, Machine, gpu_made_by

__all__ = ["ThisMachinesHardware"]

_ASKS_THE_DRIVER = ("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits")
_ANSWERS_WITHIN_SECONDS = 30


class ThisMachinesHardware:
    def __init__(self, machine: Machine) -> None:
        self._machine = machine

    def gpu(self) -> Gpu | NoGpu:
        match gpu_made_by(self._machine):
            case "Apple":
                memory_bytes = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
                return AppleSilicon("this Mac", round(memory_bytes / 2**30))
            case "NVIDIA":
                return _nvidia_card()
            case None:
                here = self._machine
                return NoGpu(f"{NEEDS}. This is {here.system} {here.release} on {here.processor}.")


def _nvidia_card() -> NvidiaCard | NoGpu:
    try:
        said = subprocess.run(
            _ASKS_THE_DRIVER, capture_output=True, text=True, check=True, timeout=_ANSWERS_WITHIN_SECONDS
        ).stdout
    except (FileNotFoundError, PermissionError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return NoGpu(f"{NEEDS}. NVIDIA's driver doesn't answer here: `nvidia-smi` has to work first.")
    if not (cards := said.strip().splitlines()):
        return NoGpu(f"{NEEDS}. NVIDIA's driver is here, but finds no card.")
    name, _, megabytes = cards[0].rpartition(",")
    return NvidiaCard(name.strip(), round(int(megabytes) / 1024))
