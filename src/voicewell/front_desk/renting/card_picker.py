"""The Card rule and the Card picker, through which every GPU is rented, a session's and a Benchmark job's alike."""

from collections.abc import AsyncIterator, Callable, Mapping
from datetime import datetime, timedelta
from decimal import Decimal

from voicewell.front_desk.renting.runpod import BenchmarkJob, Card, RunPod
from voicewell.shared.clock import Clock

__all__ = ["LONGEST_RUN", "CardPicker"]

# The Card rule's two owner-set settings: the most a GPU may cost an hour, in dollars, its disk included,
# and the only maker whose Cards are rented, by RunPod's name for it. A change to either is a reviewed code change.
PRICE_LIMIT = Decimal("1.00")
MAKER = "NVIDIA"
# The longest any GPU may run from when it is rented; RunPod itself stops it then, even with the Mac asleep. 2 hours:
# no meeting runs near it, and a runaway GPU costs about $2 at most. A change to it is a reviewed code change.
LONGEST_RUN = timedelta(hours=2)


class CardPicker:
    """Has each GPU rented on the cheapest free Card the Card rule allows, stopped by RunPod once the longest run has
    passed."""

    def __init__(self, runpod: RunPod, clock: Clock) -> None:
        self._runpod = runpod
        self._clock = clock

    async def to_try(self, memory_gb: int) -> AsyncIterator[tuple[Card, datetime]]:
        """Each Card allowed with `memory_gb`, cheapest first, to try until one has a GPU free, each with when RunPod is to
        stop a GPU rented on it now."""
        allowed = [
            card
            for card in await self._runpod.cards()
            if card.dollars_per_hour <= PRICE_LIMIT and card.memory_gb >= memory_gb and card.maker == MAKER
        ]
        # RunPod offers only Secure Cards, and says one has none free only once it is tried.
        for card in sorted(allowed, key=lambda card: card.dollars_per_hour):
            yield card, self._clock.now() + LONGEST_RUN

    async def rent_benchmark_job(
        self, job: BenchmarkJob, memory_gb: int, command: str, settings: Callable[[Card], Mapping[str, str]]
    ) -> Card | None:
        """Rents a GPU for `job` that runs `command` with `settings(card)` set as it boots, and is deleted when it ends.
        Answers its Card, or None when none is free. Raises Refused if RunPod refuses."""
        async for card, stop_at in self.to_try(memory_gb):
            if await self._runpod.rent_to_run(card, job, command, settings(card), stop_at) is not None:
                return card
        return None
