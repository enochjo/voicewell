"""Renting: starting a session's GPU on RunPod and bringing the Host's Phone into its session (ADR 26)."""

from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from datetime import timedelta
from decimal import Decimal
from functools import partial
from voicewell.clock import Clock
from voicewell.phone_link import SessionStart, StartFailed, WayIn
from voicewell.renting.front_desk_asks import HOST_PASS_ASK, HostPassAnswer, SessionGpus
from voicewell.renting.front_desk_asks.fake import FakeSessionGpus
from voicewell.renting.gpu_startup import GpuStartup
from voicewell.renting.gpu_startup.fake import FakeGpuStartup
from voicewell.card import Card
from voicewell.renting.runpod import SESSION, BenchJob, Ran, RunPod
from voicewell.renting.runpod.fake import FakeRunPod, NeverEnds

__all__ = [
    "HOST_PASS_ASK",
    "SESSION",
    "BenchJob",
    "Card",
    "FakeGpuStartup",
    "FakeRunPod",
    "FakeSessionGpus",
    "GpuStartup",
    "HostPassAnswer",
    "NeverEnds",
    "Ran",
    "Renting",
    "RunPod",
    "SessionGpus",
    "rent_on_the_cheapest_cards",
]

# Over twice the slowest whole start measured, about 4 minutes (docs/research/gpu-start-times.md).
START_LIMIT = timedelta(minutes=10)
# How often a starting GPU is asked for a Host pass; asking every 10 s added up to 10 s to a start (same note).
ASK_EVERY = timedelta(seconds=2)


async def rent_on_the_cheapest_cards(
    rent: Callable[[Card], Awaitable[str | None]], cards: Iterable[Card], price_limit: Decimal
) -> AsyncIterator[tuple[str, Card]]:
    """The Card picker, which sessions and the Bench share (ADR 26): rents GPUs with `rent`, one each time the caller
    asks for the next, each on the cheapest of `cards` that has one free and costs no more an hour than
    `price_limit` dollars, and gives each one's name with its Card the moment it is rented, so the caller holds it
    at once. Ends when no such Card has a GPU free."""
    for card in sorted(
        (card for card in cards if card.dollars_per_hour <= price_limit), key=lambda card: card.dollars_per_hour
    ):
        while gpu := await rent(card):
            yield gpu, card


class Renting:
    """Starts sessions' GPUs on RunPod, each costing no more an hour than the Price limit, `price_limit` dollars, and
    each started by `gpu_startup` and then asked through `session_gpus`. While there is no `gpu_startup`, sessions
    can't start, no GPU is ever rented for one, and nothing is asked of a session, so there need be no
    `session_gpus` either."""

    def __init__(
        self,
        runpod: RunPod,
        gpu_startup: GpuStartup | None,
        session_gpus: SessionGpus | None,
        clock: Clock,
        price_limit: Decimal,
    ) -> None:
        self._runpod = runpod
        self._gpu_startup = gpu_startup
        self._session_gpus = session_gpus
        self._clock = clock
        self._price_limit = price_limit

    async def start_session(self) -> SessionStart:
        """Starts a GPU for a new session and answers, once its session answers, with the way the Host's Phone goes
        into it, as the Phone link defines it.

        The GPU is on the cheapest Card free within the Price limit. Answers StartFailed, saying why, at once and
        renting nothing while sessions can't start, and when no such Card is free or the session doesn't answer
        within 10 minutes. On any failure, cancelling included, no GPU is left running.
        """
        if self._gpu_startup is None or self._session_gpus is None:
            return StartFailed("Sessions can't start yet. Please try again later.")
        cheapest = rent_on_the_cheapest_cards(
            partial(self._runpod.rent, rented_for=SESSION), await self._runpod.cards(), self._price_limit
        )
        gpu, _ = await anext(cheapest, (None, None))
        if gpu is None:
            return StartFailed("No GPU is free right now. Please try again later.")
        way_in = None
        try:
            await self._gpu_startup.start(gpu)
            way_in = await self._way_in_once_ready(self._session_gpus, gpu)
        finally:
            if way_in is None:
                # Every GPU is ended, even on failure, cancelling included (ADR 26).
                await self._runpod.end(gpu)
        return way_in or StartFailed("The session's GPU didn't get ready in time. Please try again.")

    async def any_session_live_or_starting(self) -> bool:
        """Whether any session is live or starting, from the moment its GPU is rented until that GPU is ended.

        It is asked of RunPod each time, so it holds across a restart of the Front desk.
        """
        # Each session runs on a GPU of its own (ADR 26).
        return SESSION in (await self._runpod.rented()).values()

    async def _way_in_once_ready(self, session_gpus: SessionGpus, gpu: str) -> WayIn | None:
        deadline = self._clock.now() + START_LIMIT
        while (answer := await session_gpus.ask(HOST_PASS_ASK, gpu)) is None:
            if self._clock.now() >= deadline:
                return None
            await self._clock.sleep(ASK_EVERY.total_seconds())
        # The Host's Phone connects at the Session address, where every session's GPU is reached (ADR 27).
        return WayIn(session_gpus.session_address, answer.host_pass)
