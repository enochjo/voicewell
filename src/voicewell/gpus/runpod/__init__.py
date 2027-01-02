from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import NewType, Protocol

__all__ = [
    "Card",
    "CardAndDisk",
    "GpuId",
    "GpuState",
    "HeldByRunPod",
    "MachineId",
    "PlacedGpu",
    "Refused",
    "RentedGpu",
    "RunPod",
    "RunPodFailed",
]

GpuId = NewType("GpuId", str)
MachineId = NewType("MachineId", str)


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
class CardAndDisk:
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


@dataclass(frozen=True)
class PlacedGpu:
    gpu: GpuId
    name: str
    machine: MachineId
    data_center: str | None
    card: str
    rented_at: datetime


class RunPodFailed(Exception):
    pass


class Refused(RunPodFailed):
    pass


class RunPod(Protocol):
    async def cards(self, disks_gb: Collection[int]) -> Mapping[int, list[Card]]: ...

    async def rent(
        self, name: str, wanted: CardAndDisk, *, start_script: str, settings: Mapping[str, str], stop_at: datetime
    ) -> GpuId | None: ...

    async def rented(self) -> list[RentedGpu]: ...

    async def placed(self) -> list[PlacedGpu]: ...

    async def log(self, gpu: GpuId) -> str | None: ...

    async def end(self, gpu: GpuId) -> None: ...
