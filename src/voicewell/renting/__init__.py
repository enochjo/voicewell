"""Renting: starting a session's GPU on RunPod and bringing the Host's Phone into its session, and renting a
Bench remake's GPU, each GPU on a Card the Card rule allows."""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from voicewell.clock import Clock
from voicewell.phone_link import SessionStart, StartFailed, WayIn
from voicewell.renting.front_desk_asks import HOST_PASS_ASK, HostPassAnswer
from voicewell.renting.card import Card
from voicewell.renting.gpus import gpus_command
from voicewell.renting.runpod import SESSION, BenchJob, GpuState, Refused, RunPod
from voicewell.renting.session_gpus import SessionGpus

__all__ = [
    "HOST_PASS_ASK",
    "SESSION",
    "BenchJob",
    "Card",
    "GpuState",
    "HostPassAnswer",
    "LONGEST_RUN",
    "Refused",
    "Renting",
    "Sessions",
    "gpus_command",
]

# The Card rule's two owner-set settings: the most a GPU may cost an hour, in dollars, its disk included,
# and the only maker whose Cards are rented, by RunPod's name for it. A change to either is a reviewed code change.
PRICE_LIMIT = Decimal("1.00")
MAKER = "NVIDIA"
# The longest any GPU may run from when it is rented; RunPod itself stops it then, even with the Mac asleep. 2 hours:
# no meeting runs near it, and a runaway GPU costs about $2 at most. A change to it is a reviewed code change.
LONGEST_RUN = timedelta(hours=2)

# Over twice the slowest whole start measured, about 4 minutes (docs/research/gpu-start-times.md).
START_LIMIT = timedelta(minutes=10)
# How often a starting GPU is asked for a Host pass; asking every 10 s added up to 10 s to a start (same note).
ASK_EVERY = timedelta(seconds=2)


@dataclass(frozen=True)
class Sessions:
    """What sessions need of Renting: `gpus` to start and ask their GPUs, and `memory_gb`, the GPU memory in GB their
    build of hearing needs. Without `gpus`, sessions can't start, and no GPU is rented for one."""

    gpus: SessionGpus | None
    memory_gb: int


class Renting:
    """Rents GPUs on RunPod for sessions and Bench jobs, each on the cheapest free Card the Card rule allows. RunPod
    itself stops each once the longest run has passed since it was rented. Without `sessions`, as for the Bench,
    sessions can't start, and no GPU is rented for one."""

    def __init__(self, runpod: RunPod, clock: Clock, sessions: Sessions | None = None) -> None:
        self._runpod = runpod
        self._clock = clock
        self._sessions = sessions

    async def start_session(self) -> SessionStart:
        """Starts a GPU for a new session and answers with the Host's Phone's way into it. Answers StartFailed, saying
        why, when sessions can't start, no Card is free or the session isn't ready in time, leaving no GPU running."""
        sessions = self._sessions
        if sessions is None or sessions.gpus is None:
            return StartFailed("Sessions can't start yet. Please try again later.")
        session_gpus = sessions.gpus
        gpu = await self._rent_on_the_cheapest_free_card(
            sessions.memory_gb, lambda card: self._runpod.rent(card, SESSION, self._stop_at())
        )
        if gpu is None:
            return StartFailed("No GPU is free right now.")
        way_in = None
        try:
            await session_gpus.start(gpu)
            way_in = await self._way_in_once_ready(session_gpus, gpu)
        finally:
            if way_in is None:
                # A failed or cancelled start never leaves a GPU billing.
                await self._runpod.end(gpu)
        return way_in or StartFailed("The session's GPU didn't get ready in time. Please try again.")

    async def rent_bench_job(
        self,
        job: BenchJob,
        memory_gb: int,
        command: str,
        settings: Callable[[Card], Mapping[str, str]],
        show: Callable[[Mapping[str, Any]], None],
    ) -> Card | None:
        """Rents a GPU for `job` that runs `command` with `settings(card)` set as it boots, and is deleted when it ends.
        Answers its Card after showing the request sent, or None when none is free. Raises Refused if RunPod refuses."""
        sent: dict[Card, Mapping[str, Any]] = {}

        async def rent(card: Card) -> Card | None:
            def keep(request: Mapping[str, Any]) -> None:
                sent[card] = request

            gpu = await self._runpod.rent_to_run(card, job, command, settings(card), self._stop_at(), keep)
            return None if gpu is None else card

        card = await self._rent_on_the_cheapest_free_card(memory_gb, rent)
        if card is None:
            return None
        # Only the request that rented is shown, not those RunPod answered had none free.
        show(sent[card])
        return card

    async def _rent_on_the_cheapest_free_card[Rented](
        self, memory_gb: int, rent: Callable[[Card], Awaitable[Rented | None]]
    ) -> Rented | None:
        """The Card picker: what `rent` answers on the cheapest Card the Card rule allows for `memory_gb` that has one
        free, or None, renting nothing, when none has."""
        # RunPod offers only Secure Cards, and says one has none free only once it is tried.
        allowed = [
            card
            for card in await self._runpod.cards()
            if card.dollars_per_hour <= PRICE_LIMIT and card.memory_gb >= memory_gb and card.maker == MAKER
        ]
        for card in sorted(allowed, key=lambda card: card.dollars_per_hour):
            if (rented := await rent(card)) is not None:
                return rented
        return None

    def _stop_at(self) -> datetime:
        """When RunPod is to stop a GPU rented now: once the longest run has passed."""
        return self._clock.now() + LONGEST_RUN

    async def any_session_live_or_starting(self) -> bool:
        """Whether any session is live or starting, from when its GPU is rented until it is ended or stopped. It holds
        across a restart of the Front desk."""
        # Each session runs on a GPU of its own.
        return any(gpu.rented_for == SESSION and gpu.state != GpuState.STOPPED for gpu in await self._runpod.rented())

    async def _way_in_once_ready(self, session_gpus: SessionGpus, gpu: str) -> WayIn | None:
        deadline = self._clock.now() + START_LIMIT
        while (answer := await session_gpus.ask(HOST_PASS_ASK, gpu)) is None:
            if self._clock.now() >= deadline:
                return None
            await self._clock.sleep(ASK_EVERY.total_seconds())
        # The Host's Phone connects at the Session address, where every session's GPU is reached.
        return WayIn(session_gpus.session_address, answer.host_pass)
