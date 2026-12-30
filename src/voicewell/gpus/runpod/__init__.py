from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import NewType, Protocol

__all__ = ["Card", "GpuId", "GpuState", "HeldByRunPod", "Machine", "Refused", "RentedGpu", "RunPod", "RunPodFailed"]

GpuId = NewType("GpuId", str)


class HeldByRunPod(StrEnum):
    ANTHROPIC_KEY = "{{ RUNPOD_SECRET_anthropic_api_key }}"
    HUGGING_FACE_KEY = "{{ RUNPOD_SECRET_huggingface_token }}"


@dataclass(frozen=True)
class Card:
    name: str
    dollars_per_hour: Decimal
    memory_gb: int
    maker: str


@dataclass(frozen=True)
class Machine:
    card: Card
    disk_gb: int


class GpuState(StrEnum):
    WAITING = "waiting"
    STARTING = "starting"
    RUNNING = "running"
    STOPPED = "stopped"


@dataclass(frozen=True)
class RentedGpu:
    gpu: GpuId
    name: str
    state: GpuState
    card: str
    dollars_per_hour: Decimal
    rented_at: datetime


class RunPodFailed(Exception):
    pass


class Refused(RunPodFailed):
    pass


class RunPod(Protocol):
    async def cards(self) -> list[Card]: ...

    @property
    def disk_dollars_per_gb_hour(self) -> Decimal: ...

    async def rent(
        self, name: str, machine: Machine, *, start_script: str, settings: Mapping[str, str], stop_at: datetime
    ) -> GpuId | None: ...

    async def rented(self) -> list[RentedGpu]: ...

    async def log(self, gpu: GpuId) -> str | None: ...

    async def end(self, gpu: GpuId) -> None: ...
