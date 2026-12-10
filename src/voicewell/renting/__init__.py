"""Renting: starting a session's GPU on RunPod and bringing the Host's Phone into its session (ADR 130), and renting a
Bench remake's GPU, each GPU on a Card the Card rule allows (ADR 161)."""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta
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
    "Refused",
    "Renting",
    "Sessions",
    "gpus_command",
]

# The Card rule's two owner-set settings (ADR 161): the most a GPU may cost an hour, in dollars, its disk included,
# and the only maker whose Cards are rented, by RunPod's name for it. A change to either is a reviewed code change.
PRICE_LIMIT = Decimal("1.00")
MAKER = "NVIDIA"

# Over twice the slowest whole start measured, about 4 minutes (docs/research/gpu-start-times.md).
START_LIMIT = timedelta(minutes=10)
# How often a starting GPU is asked for a Host pass; asking every 10 s added up to 10 s to a start (same note).
ASK_EVERY = timedelta(seconds=2)


@dataclass(frozen=True)
class Sessions:
    """How Renting starts sessions' GPUs: each started and then asked through `gpus`, for a build of hearing that
    needs `memory_gb`, in GB, of its GPU. While there are no `gpus`, sessions can't start, and no GPU is ever rented
    for one (ADR 131)."""

    gpus: SessionGpus | None
    memory_gb: int


class Renting:
    """Rents GPUs on RunPod: sessions' as `sessions` says, and Bench jobs'. Without `sessions`, as for the Bench, which
    never starts one, sessions can't start, and no GPU is ever rented for one."""

    def __init__(self, runpod: RunPod, clock: Clock, sessions: Sessions | None = None) -> None:
        self._runpod = runpod
        self._clock = clock
        self._sessions = sessions

    async def start_session(self) -> SessionStart:
        """Starts a GPU for a new session and answers, once its session answers, with the way the Host's Phone goes
        into it, as the Phone link defines it.

        The GPU is on the cheapest Card RunPod offers with one free that meets the Card rule (ADR 161): on RunPod's
        Secure machines, costing at most PRICE_LIMIT an hour, its disk included, holding at least the session's
        memory, and made by MAKER. Answers StartFailed, saying why, at once and renting nothing while sessions can't
        start, and when no such Card is free or the session doesn't answer within 10 minutes. On any failure,
        cancelling included, no GPU is left running.
        """
        sessions = self._sessions
        if sessions is None or sessions.gpus is None:
            return StartFailed("Sessions can't start yet. Please try again later.")
        session_gpus = sessions.gpus
        gpu = await self._rent_on_the_cheapest_free_card(
            sessions.memory_gb, lambda card: self._runpod.rent(card, rented_for=SESSION)
        )
        if gpu is None:
            return StartFailed("No GPU is free right now.")
        way_in = None
        try:
            await session_gpus.start(gpu)
            way_in = await self._way_in_once_ready(session_gpus, gpu)
        finally:
            if way_in is None:
                # Every GPU is ended, even on failure, cancelling included (ADR 130).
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
        """Rents one GPU at once for the Bench job `job`, on the cheapest Card RunPod offers with one free that meets
        the Card rule (ADR 161) for a build of hearing needing `memory_gb`, in GB, as a session's GPU is. It runs
        `command` with bash as it boots, reading `settings(card)` as its environment variables, so it starts its job
        with no further call, and answers with its Card, having called `show` with the request that rented it, exactly
        as sent.

        Beside its settings, the command finds RUNPOD_POD_ID, the GPU's name; RUNPOD_API_KEY, a key for that GPU
        alone; and, as PODS_ADDRESS, the address beneath which, at its name, the GPU is asked about or deleted with
        that key. The command and its settings must fit in 100 KB, the most RunPod takes in a rental request.

        Answers None, renting nothing and showing nothing, when no such Card is free. Raises Refused, with RunPod's
        reason, when RunPod refuses a request outright; nothing is then rented."""
        sent: dict[Card, Mapping[str, Any]] = {}

        async def rent(card: Card) -> Card | None:
            def keep(request: Mapping[str, Any]) -> None:
                sent[card] = request

            gpu = await self._runpod.rent_to_run(card, job, command, settings(card), keep)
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
        """The Card picker: rents with `rent` on the cheapest Card that meets the Card rule for a build needing
        `memory_gb` and has one free, reading RunPod's catalog afresh, answering what `rent` answers; None, renting
        nothing, when none does."""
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

    async def any_session_live_or_starting(self) -> bool:
        """Whether any session is live or starting, from the moment its GPU is rented until that GPU is ended or stopped.

        It is asked of RunPod each time, so it holds across a restart of the Front desk.
        """
        # Each session runs on a GPU of its own (ADR 130).
        return any(gpu.rented_for == SESSION and gpu.state != GpuState.STOPPED for gpu in await self._runpod.rented())

    async def _way_in_once_ready(self, session_gpus: SessionGpus, gpu: str) -> WayIn | None:
        deadline = self._clock.now() + START_LIMIT
        while (answer := await session_gpus.ask(HOST_PASS_ASK, gpu)) is None:
            if self._clock.now() >= deadline:
                return None
            await self._clock.sleep(ASK_EVERY.total_seconds())
        # The Host's Phone connects at the Session address, where every session's GPU is reached (ADR 110).
        return WayIn(session_gpus.session_address, answer.host_pass)
