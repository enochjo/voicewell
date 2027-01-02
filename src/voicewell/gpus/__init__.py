import logging
import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from voicewell.gpus.code import packed_code, packed_code_with
from voicewell.gpus.runpod import (
    Card,
    CardAndDisk,
    GpuState,
    HeldByRunPod,
    Refused,
    RentedGpu,
    RunPod,
    RunPodFailed,
)
from voicewell.shared.clock import Clock
from voicewell.shared.settings import as_environment
from voicewell.shared.tasks import first_done, started

__all__ = [
    "ENDS_ITSELF_AFTER",
    "LEFT_OUT_FOR",
    "NO_GPU_AVAILABLE",
    "SESSIONS",
    "Card",
    "CodeSettings",
    "GpuJob",
    "GpuNeeds",
    "GpuState",
    "Gpus",
    "HeldByRunPod",
    "Install",
    "NoGpu",
    "RentedGpu",
    "RunPodFailed",
    "card_shown",
    "install_in",
    "packed_code",
    "packed_code_with",
]

log = logging.getLogger(__name__)

_START_SCRIPT = Path(__file__).with_name("start.sh").read_text()
SESSIONS = "voicewell-session-"
_LONGEST_RUN = timedelta(hours=2)
ENDS_ITSELF_AFTER = _LONGEST_RUN - timedelta(minutes=5)
LEFT_OUT_FOR = timedelta(minutes=2)

_HIGHEST_DOLLARS_PER_HOUR = Decimal("1.00")
NO_GPU_AVAILABLE = "No GPU available. Try again in a few minutes."
_MAKER = "NVIDIA"
_LEFT_OUT_OF_A_NAME = re.compile(
    r"\b(?:NVIDIA|GeForce|Generation|Blackwell|(?:Server|Workstation) Edition|\d+g\.\d+gb)\b"
)
_INSTALLED = re.compile(r"Installed in (\d+) s, at (\S+Z)\.")
_ASKED_AGAIN_AFTER = timedelta(seconds=30)
_LOOKED_FOR_EVERY = timedelta(seconds=10)
_LISTED_WITHIN = timedelta(seconds=5)


@dataclass(frozen=True)
class GpuNeeds:
    memory_gb: int
    disk_gb: int


@dataclass(frozen=True)
class GpuJob:
    name: str
    needs: GpuNeeds
    code_address: str
    code_headers: Mapping[str, str]
    start_script: str
    settings: Mapping[str, str]


@dataclass(frozen=True)
class CodeSettings:
    code_address: str
    code_headers: str


@dataclass(frozen=True)
class NoGpu:
    why: str | None


@dataclass(frozen=True)
class Install:
    began_at: datetime
    ended_at: datetime


@dataclass(frozen=True)
class _Unanswered:
    refused: bool


class Gpus:
    def __init__(self, runpod: RunPod, clock: Clock) -> None:
        self._runpod = runpod
        self._clock = clock

    async def rent(self, job: GpuJob, why_not: Callable[[Card], str | None]) -> RentedGpu | NoGpu:
        cards = await _answered(
            self._runpod.cards({job.needs.disk_gb}),
            if_not=f"RunPod didn't say which Cards it offers, so no GPU was rented for {job.name}",
        )
        if isinstance(cards, _Unanswered):
            return NoGpu("No GPU could be rented right now.")
        refused: str | None = None
        for card in _fitting(job.needs, cards[job.needs.disk_gb]):
            if (why := why_not(card)) is not None:
                refused = refused or why
                continue
            rental = await self._rental_on(card, job)
            if rental is not None:
                return rental
        return NoGpu(refused or NO_GPU_AVAILABLE)

    async def _rental_on(self, card: Card, job: GpuJob) -> RentedGpu | NoGpu | None:
        now = self._clock.now()
        settings = CodeSettings(
            job.code_address,
            "\n".join(f"{name}: {value}" for name, value in job.code_headers.items()),
        )
        asked = self._runpod.rent(
            job.name,
            CardAndDisk(card, job.needs.disk_gb),
            start_script=_START_SCRIPT + job.start_script,
            settings={**job.settings, **as_environment(settings), "HF_TOKEN": HeldByRunPod.HUGGING_FACE_KEY},
            stop_at=now + _LONGEST_RUN,
        )
        match await _answered(asked, if_not=f"RunPod didn't say that it rented a GPU for {job.name}"):
            case None:
                return None
            case _Unanswered(refused=True):
                return NoGpu("No GPU could be rented right now.")
            case _Unanswered():
                return await self.found(job.name)
            case gpu:
                return RentedGpu(gpu, job.name, GpuState.WAITING, card.name, card.dollars_per_hour, now)

    async def cards_for(self, needs: Sequence[GpuNeeds]) -> list[list[Card]]:
        asked = self._runpod.cards({each.disk_gb for each in needs})
        asking = started(_answered(asked, if_not="RunPod didn't say which Cards it offers now"))
        await first_done(asking, self._clock.sleep(_LISTED_WITHIN.total_seconds()))
        cards = asking.result() if asking.done() else None
        asking.cancel()
        if cards is None or isinstance(cards, _Unanswered):
            return [[] for _ in needs]
        return [_fitting(each, cards[each.disk_gb]) for each in needs]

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

    async def log(self, name: str) -> str | None:
        logged = await _answered(self._log_of(name), if_not=f"RunPod didn't give the log of {name}")
        return None if isinstance(logged, _Unanswered) else logged

    async def _log_of(self, name: str) -> str | None:
        gpu = await self.named(name)
        return None if gpu is None else await self._runpod.log(gpu.gpu)

    async def end(self, name: str) -> None:
        missing_since: datetime | None = None
        while True:
            ended = await _answered(self._end_every(name), if_not=f"RunPod didn't end {name}; it is asked again")
            if not isinstance(ended, _Unanswered):
                now = self._clock.now()
                missing_since = missing_since or now
                if ended or now - missing_since >= LEFT_OUT_FOR:
                    return
            await self._clock.sleep(_ASKED_AGAIN_AFTER.total_seconds())

    async def _end_every(self, name: str) -> int:
        found = [gpu for gpu in await self._runpod.rented() if gpu.name == name]
        for gpu in found:
            await self._runpod.end(gpu.gpu)
        return len(found)


def _fitting(needs: GpuNeeds, cards: Sequence[Card]) -> list[Card]:
    allowed = (
        card
        for card in cards
        if card.dollars_per_hour <= _HIGHEST_DOLLARS_PER_HOUR
        and card.memory_gb >= needs.memory_gb
        and card.maker == _MAKER
    )
    return sorted(allowed, key=lambda card: card.dollars_per_hour)


def card_shown(name: str) -> str:
    return " ".join(_LEFT_OUT_OF_A_NAME.sub("", name).split())


def install_in(log: str) -> Install | None:
    said = _INSTALLED.search(log)
    if said is None:
        return None
    ended_at = datetime.fromisoformat(said[2])
    return Install(ended_at - timedelta(seconds=int(said[1])), ended_at)


async def _answered[T](ask: Awaitable[T], *, if_not: str) -> T | _Unanswered:
    try:
        return await ask
    except RunPodFailed as failed:
        log.exception("%s", if_not)
        return _Unanswered(refused=isinstance(failed, Refused))
