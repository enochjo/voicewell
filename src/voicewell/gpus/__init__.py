import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from voicewell.gpus.code import packed_code, packed_code_with
from voicewell.gpus.runpod import (
    Card,
    GpuState,
    HeldByRunPod,
    Refused,
    RentedGpu,
    RunPod,
    RunPodFailed,
)
from voicewell.shared.clock import Clock

__all__ = [
    "ENDS_ITSELF_AFTER",
    "LEFT_OUT_FOR",
    "SESSIONS",
    "Card",
    "GpuJob",
    "GpuState",
    "Gpus",
    "HeldByRunPod",
    "NoGpu",
    "RentedGpu",
    "RunPodFailed",
    "packed_code",
    "packed_code_with",
]

log = logging.getLogger(__name__)

_START_SCRIPT = Path(__file__).with_name("start.sh").read_text()
SESSIONS = "voicewell-session-"
_LONGEST_RUN = timedelta(hours=2)
ENDS_ITSELF_AFTER = _LONGEST_RUN - timedelta(minutes=5)
LEFT_OUT_FOR = timedelta(minutes=2)

_PRICE_LIMIT = Decimal("1.00")
_MEMORY_GB = 16
_MAKER = "NVIDIA"
_ASKED_AGAIN_AFTER = timedelta(seconds=30)
_LOOKED_FOR_EVERY = timedelta(seconds=10)


@dataclass(frozen=True)
class GpuJob:
    name: str
    code_address: str
    code_headers: Mapping[str, str]
    start_script: str
    settings: Mapping[str, str]


@dataclass(frozen=True)
class NoGpu:
    why: str | None


class Gpus:
    def __init__(self, runpod: RunPod, clock: Clock) -> None:
        self._runpod = runpod
        self._clock = clock

    async def rent(self, job: GpuJob, why_not: Callable[[Card], str | None]) -> RentedGpu | NoGpu:
        try:
            cards = await self._runpod.cards()
        except RunPodFailed:
            log.exception("RunPod didn't say which Cards it offers, so no GPU was rented for %s", job.name)
            return NoGpu("No GPU could be rented right now.")
        allowed = [
            card
            for card in cards
            if card.dollars_per_hour <= _PRICE_LIMIT and card.memory_gb >= _MEMORY_GB and card.maker == _MAKER
        ]
        refused: str | None = None
        for card in sorted(allowed, key=lambda card: card.dollars_per_hour):
            if (why := why_not(card)) is not None:
                refused = refused or why
                continue
            rental = await self._rental_on(card, job)
            if rental is not None:
                return rental
        return NoGpu(refused or "No GPU is free right now.")

    async def _rental_on(self, card: Card, job: GpuJob) -> RentedGpu | NoGpu | None:
        now = self._clock.now()
        try:
            gpu = await self._runpod.rent(
                job.name,
                card,
                start_script=_START_SCRIPT + job.start_script,
                settings={
                    **job.settings,
                    "CODE_ADDRESS": job.code_address,
                    "CODE_HEADERS": "\n".join(f"{name}: {value}" for name, value in job.code_headers.items()),
                    "HF_TOKEN": HeldByRunPod.HUGGING_FACE_KEY,
                },
                stop_at=now + _LONGEST_RUN,
            )
        except Refused:
            log.exception("RunPod refused to rent a GPU for %s", job.name)
            return NoGpu("No GPU could be rented right now.")
        except RunPodFailed:
            log.exception("RunPod didn't say whether it rented a GPU for %s", job.name)
            return await self.found(job.name)
        return (
            None if gpu is None else RentedGpu(gpu, job.name, GpuState.WAITING, card.name, card.dollars_per_hour, now)
        )

    async def found(self, name: str) -> RentedGpu | NoGpu:
        until = self._clock.now() + LEFT_OUT_FOR
        while True:
            try:
                if (gpu := await self.named(name)) is not None:
                    return gpu
            except RunPodFailed:
                log.exception("RunPod didn't say whether %s is rented; it is asked again", name)
            if self._clock.now() >= until:
                return NoGpu(None)
            await self._clock.sleep(_LOOKED_FOR_EVERY.total_seconds())

    async def named(self, name: str) -> RentedGpu | None:
        return next((gpu for gpu in await self._runpod.rented() if gpu.name == name), None)

    async def rented(self) -> list[RentedGpu]:
        return await self._runpod.rented()

    async def log(self, name: str) -> str | None:
        try:
            gpu = await self.named(name)
            return None if gpu is None else await self._runpod.log(gpu.gpu)
        except RunPodFailed:
            log.exception("RunPod didn't give the log of %s", name)
            return None

    async def end(self, name: str) -> None:
        missing_since: datetime | None = None
        while True:
            try:
                if found := [gpu for gpu in await self._runpod.rented() if gpu.name == name]:
                    for gpu in found:
                        await self._runpod.end(gpu.gpu)
                    return
                now = self._clock.now()
                missing_since = missing_since or now
                if now - missing_since >= LEFT_OUT_FOR:
                    return
            except RunPodFailed:
                log.exception("RunPod didn't end %s; it is asked again", name)
            await self._clock.sleep(_ASKED_AGAIN_AFTER.total_seconds())
