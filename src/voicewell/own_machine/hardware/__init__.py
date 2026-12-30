from dataclasses import dataclass
from typing import Protocol

__all__ = ["AppleSilicon", "Gpu", "Hardware", "NoGpu", "NvidiaCard"]


@dataclass(frozen=True)
class NvidiaCard:
    name: str
    memory_gb: int


@dataclass(frozen=True)
class AppleSilicon:
    name: str
    memory_gb: int


type Gpu = NvidiaCard | AppleSilicon


@dataclass(frozen=True)
class NoGpu:
    why: str


class Hardware(Protocol):
    def gpu(self) -> Gpu | NoGpu: ...
