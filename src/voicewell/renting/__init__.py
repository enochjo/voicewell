"""Renting: starting a session's GPU on RunPod and bringing the Host's Phone into its session (ADR 130)."""

from collections.abc import Sequence
from datetime import timedelta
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
    "SESSION_CARDS",
    "BenchJob",
    "Card",
    "GpuState",
    "HostPassAnswer",
    "Refused",
    "Renting",
    "RunPod",
    "gpus_command",
]

# The Cards a session's GPU may be rented on, by RunPod's name, cheapest first, as the owner approved them on
# 7 December 2026: every Secure Cloud Card holding the GPU listener, at least 16 GB (ADR 121), that cost $1 an hour or
# less that day. Sold-out Cards stay on, since stock comes back. A change to this list is a reviewed code change.
SESSION_CARDS = (
    "NVIDIA RTX 2000 Ada Generation",  # 16 GB
    "NVIDIA RTX A4000",  # 16 GB
    "NVIDIA RTX A4500",  # 20 GB
    "NVIDIA RTX A5000",  # 24 GB
    "NVIDIA RTX 4000 Ada Generation",  # 20 GB
    "NVIDIA GeForce RTX 3090",  # 24 GB
    "NVIDIA RTX PRO 4000 Blackwell",  # 24 GB
    "NVIDIA A40",  # 48 GB
    "NVIDIA L4",  # 24 GB
    "NVIDIA RTX A6000",  # 48 GB
    "NVIDIA RTX PRO 4500 Blackwell",  # 32 GB
    "NVIDIA RTX PRO 4500 Blackwell Server Edition",  # 32 GB
    "NVIDIA L40",  # 48 GB
    "NVIDIA GeForce RTX 4090",  # 24 GB
    "NVIDIA RTX PRO 5000 Blackwell",  # 48 GB
)

# Over twice the slowest whole start measured, about 4 minutes (docs/research/gpu-start-times.md).
START_LIMIT = timedelta(minutes=10)
# How often a starting GPU is asked for a Host pass; asking every 10 s added up to 10 s to a start (same note).
ASK_EVERY = timedelta(seconds=2)


class Renting:
    """Starts sessions' GPUs on RunPod, each on one of `session_cards`, the Cards a session may rent by RunPod's name
    in the order they are tried, and each started and then asked through `session_gpus`. While there are no
    `session_gpus`, sessions can't start, and no GPU is ever rented for one (ADR 131)."""

    def __init__(
        self, runpod: RunPod, session_gpus: SessionGpus | None, clock: Clock, session_cards: Sequence[str]
    ) -> None:
        self._runpod = runpod
        self._session_gpus = session_gpus
        self._clock = clock
        self._session_cards = session_cards

    async def start_session(self) -> SessionStart:
        """Starts a GPU for a new session and answers, once its session answers, with the way the Host's Phone goes
        into it, as the Phone link defines it.

        The GPU is on the first of the session Cards, in their order, that RunPod offers with one free. Answers
        StartFailed, saying why, at once and renting nothing while sessions can't start, and when none of them is free
        or the session doesn't answer within 10 minutes. On any failure, cancelling included, no GPU is left running.
        """
        session_gpus = self._session_gpus
        if session_gpus is None:
            return StartFailed("Sessions can't start yet. Please try again later.")
        gpu = await self._rent_the_first_free_card()
        if gpu is None:
            return StartFailed("No GPU is free right now. Please try again later.")
        way_in = None
        try:
            await session_gpus.start(gpu)
            way_in = await self._way_in_once_ready(session_gpus, gpu)
        finally:
            if way_in is None:
                # Every GPU is ended, even on failure, cancelling included (ADR 130).
                await self._runpod.end(gpu)
        return way_in or StartFailed("The session's GPU didn't get ready in time. Please try again.")

    async def _rent_the_first_free_card(self) -> str | None:
        offered = {card.name: card for card in await self._runpod.cards()}
        for name in self._session_cards:
            if name in offered and (gpu := await self._runpod.rent(offered[name], rented_for=SESSION)):
                return gpu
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
