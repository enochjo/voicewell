from dataclasses import dataclass
from typing import Protocol

from voicewell.shared.machines import GpuMaker

__all__ = ["Gpu", "Hardware", "NoGpu"]


@dataclass(frozen=True)
class Gpu:
    made_by: GpuMaker
    name: str
    memory_gb: int


@dataclass(frozen=True)
class NoGpu:
    why: str


class Hardware(Protocol):
    def gpu(self) -> Gpu | NoGpu: ...
