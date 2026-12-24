"""Rents GPUs that run our code, each known by the name its renter gave it, and sees to their end. Which Card each is
rented on, and all that is RunPod's, stay inside."""

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from voicewell.gpus.code import packed_code
from voicewell.gpus.runpod import Card, GpuState, Refused, RentedGpu, RunPod, RunPodFailed, filled_in_by_runpod
from voicewell.shared.clock import Clock

__all__ = [
    "LEFT_OUT_FOR",
    "LONGEST_RUN",
    "SESSIONS",
    "AnswerLost",
    "Card",
    "GpuJob",
    "GpuState",
    "Gpus",
    "NoGpu",
    "RentedGpu",
    "RunPodFailed",
    "filled_in_by_runpod",
    "packed_code",
]

log = logging.getLogger(__name__)

# What the name of every session's GPU, and of no other, begins with.
SESSIONS = "voicewell-session-"
# The longest any GPU runs from when it is rented; RunPod itself stops it then, even with the Mac asleep. No meeting runs
# near it, and a runaway GPU costs about $2 at most.
LONGEST_RUN = timedelta(hours=2)
# How long `named` and `rented` may leave out a GPU that is there, or list one rented late. Guessed.
LEFT_OUT_FOR = timedelta(minutes=2)

# The Card rule's two owner-set settings: the most a GPU may cost an hour, in dollars, its disk included, and the only
# maker whose Cards are rented, by RunPod's name for it.
_PRICE_LIMIT = Decimal("1.00")
_MAKER = "NVIDIA"
# How long until RunPod is asked again to end a GPU it failed to end or didn't list. Guessed.
_ASKED_AGAIN_AFTER = timedelta(seconds=30)


@dataclass(frozen=True)
class GpuJob:
    """What a GPU is rented for: to run `start_script`, a bash script, as it boots, and be gone once that ends."""

    # The one name the GPU is found and ended by, such as voicewell-session-1a2b, so no two jobs may share one.
    name: str
    # The GPU memory, in GB, it needs at least.
    memory_gb: int
    start_script: str
    # The script's environment variables, given the Card the GPU is rented on.
    settings: Callable[[Card], Mapping[str, str]]


@dataclass(frozen=True)
class NoGpu:
    """No GPU was rented, for sure, and `why`, in words for the Host."""

    why: str


@dataclass(frozen=True)
class AnswerLost:
    """Whether a GPU was rented isn't known. If one was, `named` finds it within LEFT_OUT_FOR."""


class Gpus:
    """The GPUs rented on the RunPod account."""

    def __init__(self, runpod: RunPod, clock: Clock) -> None:
        self._runpod = runpod
        self._clock = clock

    async def rent(self, job: GpuJob, why_not: Callable[[Card], str | None]) -> RentedGpu | NoGpu | AnswerLost:
        """A GPU for `job` on the cheapest free Card the Card rule allows. `why_not` is asked just before each Card is tried,
        and what it says against one ends it. Asked again after a lost answer, it may rent a second."""
        try:
            cards = await self._runpod.cards()
        except RunPodFailed:
            log.exception("RunPod didn't say which Cards it offers, so no GPU was rented for %s", job.name)
            return NoGpu("No GPU could be rented right now.")
        allowed = [
            card
            for card in cards
            if card.dollars_per_hour <= _PRICE_LIMIT and card.memory_gb >= job.memory_gb and card.maker == _MAKER
        ]
        # RunPod says a Card has no GPU free only once it is tried.
        for card in sorted(allowed, key=lambda card: card.dollars_per_hour):
            # What rules a Card out, such as its price, rules out every one after it, as none is cheaper.
            if (why := why_not(card)) is not None:
                return NoGpu(why)
            now = self._clock.now()
            try:
                gpu = await self._runpod.rent(job.name, card, job.start_script, job.settings(card), now + LONGEST_RUN)
            except Refused:
                log.exception("RunPod refused to rent a GPU for %s", job.name)
                return NoGpu("No GPU could be rented right now.")
            except RunPodFailed:
                log.exception("RunPod didn't say whether it rented a GPU for %s", job.name)
                return AnswerLost()
            if gpu is not None:
                return RentedGpu(gpu, job.name, GpuState.WAITING, card.name, card.dollars_per_hour, now)
        return NoGpu("No GPU is free right now.")

    async def named(self, name: str) -> RentedGpu | None:
        """The GPU named `name`, or None when RunPod lists none. Raises RunPodFailed when RunPod doesn't say."""
        return next((gpu for gpu in await self._runpod.rented() if gpu.name == name), None)

    async def rented(self) -> list[RentedGpu]:
        """Every GPU RunPod lists on the account, whoever rented it. Raises RunPodFailed when RunPod doesn't say."""
        return await self._runpod.rented()

    async def log(self, name: str) -> str | None:
        """The last lines the GPU named `name` logged, or None when RunPod doesn't give them, as once it is gone."""
        try:
            gpu = await self.named(name)
            return None if gpu is None else await self._runpod.log(gpu.gpu)
        except RunPodFailed:
            log.exception("RunPod didn't give the log of %s", name)
            return None

    async def end(self, name: str) -> None:
        """Ends every GPU named `name`, so none is billed any more, trying until RunPod has. With none listed, it returns
        only after LEFT_OUT_FOR, ending any that shows up meanwhile."""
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
