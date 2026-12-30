from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal, NewType, Protocol

from voicewell.shared.keys import Key
from voicewell.shared.tasks import WentWrong

__all__ = [
    "ANTHROPIC_KEY_HELD",
    "HUGGING_FACE_KEY_HELD",
    "Card",
    "GpuId",
    "GpuState",
    "NoLog",
    "NoneFree",
    "Refused",
    "RentedGpu",
    "RunPod",
    "RunPodFailed",
]


ANTHROPIC_KEY_HELD = Key("{{ RUNPOD_SECRET_anthropic_api_key }}")
HUGGING_FACE_KEY_HELD = "{{ RUNPOD_SECRET_huggingface_token }}"
GpuId = NewType("GpuId", str)


@dataclass(frozen=True)
class Card:
    name: str
    dollars_per_hour: Decimal
    memory_gb: int
    maker: Literal["NVIDIA", "another"]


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
class NoneFree(WentWrong):
    pass


@dataclass(frozen=True)
class NoLog(WentWrong):
    pass


class RunPodFailed(Exception):
    pass


class Refused(RunPodFailed):
    pass


class RunPod(Protocol):
    async def cards(self) -> list[Card]: ...

    async def rent(
        self, name: str, card: Card, *, start_script: str, settings: Mapping[str, str], stop_at: datetime
    ) -> GpuId | NoneFree: ...

    async def rented(self) -> list[RentedGpu]: ...

    async def log(self, gpu: GpuId) -> str | NoLog: ...

    async def end(self, gpu: GpuId) -> None: ...
