"""Renting: starting a session's GPU on RunPod and bringing the Host's Phone into its session (ADR 26)."""

from datetime import timedelta
from decimal import Decimal

from voicewell.clock import Clock
from voicewell.renting.gpu_startup import HOST_PASS_ASK, HostPassAnswer, SessionGpus, WayIn
from voicewell.renting.gpu_startup.fake import FakeSessionGpus
from voicewell.renting.runpod import Card, RunPod
from voicewell.renting.runpod.fake import FakeRunPod

__all__ = [
    "HOST_PASS_ASK",
    "Card",
    "FakeRunPod",
    "FakeSessionGpus",
    "HostPassAnswer",
    "Renting",
    "RunPod",
    "SessionGpus",
    "StartFailed",
    "WayIn",
]

# Over twice the slowest whole start measured, about 4 minutes (docs/research/gpu-start-times.md).
START_LIMIT = timedelta(minutes=10)
# How often a starting GPU is asked for a Host pass; asking every 10 s added up to 10 s to a start (same note).
ASK_EVERY = timedelta(seconds=2)


class StartFailed(Exception):
    """A session couldn't start. Its message says why, plainly enough to show the Host, and no GPU was left running."""


class Renting:
    """Starts sessions' GPUs on RunPod, each costing no more an hour than the Price limit, `price_limit` dollars."""

    def __init__(self, runpod: RunPod, session_gpus: SessionGpus, clock: Clock, price_limit: Decimal) -> None:
        self._runpod = runpod
        self._session_gpus = session_gpus
        self._clock = clock
        self._price_limit = price_limit

    async def start_session(self) -> WayIn:
        """Starts a GPU for a new session and returns the way the Host's Phone goes into it, once its session answers.

        The GPU is on the cheapest Card free within the Price limit. Raises StartFailed when no such Card is free
        or the session doesn't answer within 10 minutes. On any failure, cancelling included, no GPU is left running.
        """
        gpu = await self._rent_cheapest_card()
        try:
            deadline = self._clock.now() + START_LIMIT
            while (answer := await self._session_gpus.ask(HOST_PASS_ASK, gpu)) is None:
                if self._clock.now() >= deadline:
                    raise StartFailed("The session's GPU didn't get ready in time. Please try again.")
                await self._clock.sleep(ASK_EVERY.total_seconds())
        except BaseException:
            # Every GPU is ended, even on failure (ADR 26).
            await self._runpod.end(gpu)
            raise
        # The Host's Phone connects at the Session address, where every session's GPU is reached (ADR 27).
        return WayIn(self._session_gpus.session_address, answer.host_pass)

    async def any_session_live_or_starting(self) -> bool:
        """Whether any session is live or starting, from the moment its GPU is rented until that GPU is ended.

        It is asked of RunPod each time, so it holds across a restart of the Front desk.
        """
        # Each session runs on a GPU of its own (ADR 26).
        return bool(await self._runpod.rented())

    async def _rent_cheapest_card(self) -> str:
        cards = [card for card in await self._runpod.cards() if card.dollars_per_hour <= self._price_limit]
        for card in sorted(cards, key=lambda card: card.dollars_per_hour):
            if gpu := await self._runpod.rent(card):
                return gpu
        raise StartFailed("No GPU is free right now. Please try again later.")
