import platform
from dataclasses import dataclass
from typing import Literal

__all__ = ["NEEDS", "GpuMaker", "Machine", "gpu_made_by", "this_machine"]

type GpuMaker = Literal["Apple", "NVIDIA"]

NEEDS = "Voicewell needs an NVIDIA graphics card on 64-bit Linux, or a Mac with Apple Silicon and macOS 14 or later"
_OLDEST_MACOS = 14


@dataclass(frozen=True)
class Machine:
    system: str
    release: str
    processor: str


def this_machine() -> Machine:
    if platform.system() == "Darwin":
        return Machine("macOS", platform.mac_ver()[0], platform.machine())
    return Machine(platform.system(), platform.release(), platform.machine())


def gpu_made_by(machine: Machine) -> GpuMaker | None:
    match machine.system, machine.processor:
        case "Linux", "x86_64":
            return "NVIDIA"
        case "macOS", "arm64" if int(machine.release.partition(".")[0]) >= _OLDEST_MACOS:
            return "Apple"
        case _:
            return None
