import os
import platform
import subprocess

from voicewell.own_machine.hardware import AppleSilicon, Gpu, NoGpu, NvidiaCard

__all__ = ["ThisMachinesHardware"]

_NEEDS = "Voicewell needs an NVIDIA graphics card on 64-bit Linux, or a Mac with Apple Silicon"
_ASKS_THE_DRIVER = ("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits")
_ANSWERS_WITHIN_SECONDS = 30


class ThisMachinesHardware:
    def gpu(self) -> Gpu | NoGpu:
        match platform.system(), platform.machine():
            case "Darwin", "arm64":
                memory_bytes = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
                return AppleSilicon("this Mac", round(memory_bytes / 2**30))
            case "Linux", "x86_64":
                return _nvidia_card()
            case system, processor:
                return NoGpu(f"{_NEEDS}. This is {system} on {processor}.")


def _nvidia_card() -> NvidiaCard | NoGpu:
    try:
        said = subprocess.run(
            _ASKS_THE_DRIVER, capture_output=True, text=True, check=True, timeout=_ANSWERS_WITHIN_SECONDS
        ).stdout
    except (FileNotFoundError, PermissionError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return NoGpu(f"{_NEEDS}. NVIDIA's driver doesn't answer here: `nvidia-smi` has to work first.")
    if not (cards := said.strip().splitlines()):
        return NoGpu(f"{_NEEDS}. NVIDIA's driver is here, but finds no card.")
    name, _, megabytes = cards[0].rpartition(",")
    return NvidiaCard(name.strip(), round(int(megabytes) / 1024))
