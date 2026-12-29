import logging
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from voicewell.gpus.code import packed_code, packed_code_with
from voicewell.gpus.runpod import (
    Card,
    GpuState,
    HeldByRunPod,
    NoLog,
    NoneFree,
    Refused,
    RentedGpu,
    RunPod,
    RunPodFailed,
)
from voicewell.shared.clock import Clock
from voicewell.shared.settings import as_environment
from voicewell.shared.shipped import shipped_beside
from voicewell.shared.tasks import WentWrong

__all__ = [
    "ENDS_ITSELF_AFTER",
    "LEFT_OUT_FOR",
    "SESSIONS",
    "Card",
    "CodeSettings",
    "GpuJob",
    "GpuState",
    "Gpus",
    "HeldByRunPod",
    "MayEnd",
    "MayRent",
    "NoGpu",
    "NoLog",
    "RentedGpu",
    "RunPodFailed",
    "packed_code",
    "packed_code_with",
]

log = logging.getLogger(__name__)

_GPU_SCRIPT = shipped_beside(__file__, name="start.sh")
SESSIONS = "voicewell-session-"
_LONGEST_RUN = timedelta(hours=2)
ENDS_ITSELF_AFTER = _LONGEST_RUN - timedelta(minutes=5)
LEFT_OUT_FOR = timedelta(minutes=2)

_PRICE_LIMIT = Decimal("1.00")
_MEMORY_GB = 16
_NOT_RENTED = "No GPU could be rented right now."
_ASKED_AGAIN_AFTER = timedelta(seconds=30)
_LOOKED_FOR_EVERY = timedelta(seconds=10)


@dataclass(frozen=True)
class MayRent:
    gpu: str


@dataclass(frozen=True)
class MayEnd:
    gpu: str


@dataclass(frozen=True)
class GpuJob:
    code_address: str
    code_headers: Mapping[str, str]
    start_script: str
    settings: Mapping[str, str]


@dataclass(frozen=True)
class CodeSettings:
    code_address: str
    code_headers: str


@dataclass(frozen=True)
class NoGpu(WentWrong):
    why: str | None


@dataclass(frozen=True)
class _Unanswered(WentWrong):
    refused: bool


class Gpus:
    def __init__(self, runpod: RunPod, clock: Clock) -> None:
        self._runpod = runpod
        self._clock = clock

    @asynccontextmanager
    async def rented_for(
        self, name: str, job: GpuJob, why_not: Callable[[Card], str | None]
    ) -> AsyncGenerator[RentedGpu | NoGpu, None]:
        rental: RentedGpu | NoGpu = NoGpu(None)
        try:
            rental = await self.rent(MayRent(name), job, why_not)
            yield rental
        finally:
            if isinstance(rental, RentedGpu) or rental.why is None:
                await self.end(MayEnd(name))

    async def rent(self, may: MayRent, job: GpuJob, why_not: Callable[[Card], str | None]) -> RentedGpu | NoGpu:
        name = may.gpu
        cards = await _answered(
            self._runpod.cards(),
            if_not=f"RunPod didn't say which Cards it offers, so no GPU was rented for {name}",
        )
        if isinstance(cards, _Unanswered):
            return NoGpu(_NOT_RENTED)
        allowed = [
            card
            for card in cards
            if card.dollars_per_hour <= _PRICE_LIMIT and card.memory_gb >= _MEMORY_GB and card.maker == "NVIDIA"
        ]
        refused: str | None = None
        for card in sorted(allowed, key=lambda card: card.dollars_per_hour):
            if (why := why_not(card)) is not None:
                refused = why if refused is None else refused
                continue
            rental = await self._rental_on(card, name, job)
            if not isinstance(rental, NoneFree):
                return rental
        return NoGpu("No GPU is free right now." if refused is None else refused)

    async def _rental_on(self, card: Card, name: str, job: GpuJob) -> RentedGpu | NoGpu | NoneFree:
        now = self._clock.now()
        settings = CodeSettings(
            job.code_address,
            code_headers="\n".join(f"{header}: {value}" for header, value in job.code_headers.items()),
        )
        asked = self._runpod.rent(
            name,
            card,
            start_script=_GPU_SCRIPT + job.start_script,
            settings={**job.settings, **as_environment(settings), "HF_TOKEN": HeldByRunPod.HUGGING_FACE_KEY},
            stop_at=now + _LONGEST_RUN,
        )
        match await _answered(asked, if_not=f"RunPod didn't say that it rented a GPU for {name}"):
            case NoneFree() as none:
                return none
            case _Unanswered(refused=True):
                return NoGpu(_NOT_RENTED)
            case _Unanswered():
                return await self.found(name)
            case str() as gpu:
                return RentedGpu(
                    gpu,
                    name=name,
                    state=GpuState.WAITING,
                    card=card.name,
                    dollars_per_hour=card.dollars_per_hour,
                    rented_at=now,
                )

    async def found(self, name: str) -> RentedGpu | NoGpu:
        until = self._clock.now() + LEFT_OUT_FOR
        while True:
            gpu = await _answered(
                self.named(name), if_not=f"RunPod didn't say whether {name} is rented; it is asked again"
            )
            if isinstance(gpu, RentedGpu):
                return gpu
            if self._clock.now() >= until:
                return NoGpu(None)
            await self._clock.sleep(_LOOKED_FOR_EVERY.total_seconds())

    async def named(self, name: str) -> RentedGpu | None:
        return next((gpu for gpu in await self._runpod.rented() if gpu.name == name), None)

    async def rented(self, named_from: str) -> list[RentedGpu]:
        return [gpu for gpu in await self._runpod.rented() if gpu.name.startswith(named_from)]

    async def log(self, name: str) -> str | NoLog:
        logged = await _answered(self._log_of(name), if_not=f"RunPod didn't give the log of {name}")
        return NoLog() if isinstance(logged, _Unanswered) else logged

    async def _log_of(self, name: str) -> str | NoLog:
        gpu = await self.named(name)
        return NoLog() if gpu is None else await self._runpod.log(gpu.gpu)

    async def end(self, may: MayEnd) -> None:
        missing_since: datetime | None = None
        while True:
            ended = await _answered(self._end_every(may), if_not=f"RunPod didn't end {may.gpu}; it is asked again")
            if not isinstance(ended, _Unanswered):
                now = self._clock.now()
                missing_since = missing_since or now
                if ended or now - missing_since >= LEFT_OUT_FOR:
                    return
            await self._clock.sleep(_ASKED_AGAIN_AFTER.total_seconds())

    async def _end_every(self, may: MayEnd) -> int:
        found = [gpu for gpu in await self._runpod.rented() if gpu.name == may.gpu]
        for gpu in found:
            await self._runpod.end(gpu.gpu)
        return len(found)


async def _answered[T](ask: Awaitable[T], *, if_not: str) -> T | _Unanswered:
    try:
        return await ask
    except RunPodFailed as failed:
        log.exception("%s", if_not)
        return _Unanswered(refused=isinstance(failed, Refused))
