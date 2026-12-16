"""Renting: starting a session's GPU on RunPod and bringing Phones into its session, and renting a GPU to make the
Benchmark's Stored model outputs, each GPU on a Card the Card rule allows."""

import asyncio
import hmac
import secrets
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from voicewell.clock import Clock
from voicewell.phone_link import (
    GettingAGpu,
    GuestWayIn,
    SessionGone,
    SessionStart,
    SettingUp,
    StartFailed,
    Starting,
    StartProgress,
    WayIn,
)
from voicewell.renting.front_desk_asks import HOST_PASS_ASK, INVITE_ASK, HostPassAnswer, InviteAnswer, carries
from voicewell.renting.card import Card
from voicewell.renting.gpus import gpus_command
from voicewell.renting.runpod import SESSION, BenchmarkJob, GpuState, Refused, RentedFor, RentedGpu, RunPod
from voicewell.renting.session_gpus import CODE_PATH, SessionGpus

__all__ = [
    "CODE_PATH",
    "HOST_PASS_ASK",
    "SESSION",
    "BenchmarkJob",
    "Card",
    "GpuState",
    "HostPassAnswer",
    "INVITE_ASK",
    "InviteAnswer",
    "LONGEST_RUN",
    "Refused",
    "RentedFor",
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
# The permanent id of the one Group every session is held for until Groups exist.
GROUP = "trial"


@dataclass
class _OnItsGpu:
    """A session started on the GPU named `gpu`, holding `shared_secret`, with its `invite` once it is ready."""

    gpu: str
    shared_secret: str
    invite: str | None = None


@dataclass
class _Note:
    """The Front desk's note of the one session started last: the Host mark kept by the Phone that started it, the
    mark that lets any other Phone that starts it meanwhile in as a Guest's, and where its start got to."""

    host_mark: str
    guest_mark: str
    start: _OnItsGpu | StartFailed


@dataclass(frozen=True)
class Sessions:
    """What sessions need of Renting: `gpus` to start and ask their GPUs, and `memory_gb`, the GPU memory in GB their
    build of hearing needs. Without `gpus`, sessions can't start, and no GPU is rented for one."""

    gpus: SessionGpus | None
    memory_gb: int


class Renting:
    """Rents GPUs on RunPod for sessions and Benchmark jobs, each on the cheapest free Card the Card rule allows. RunPod
    itself stops each once the longest run has passed since it was rented. At most one session starts or runs at once,
    noted in memory alone. Without `sessions`, as for the Benchmark, sessions can't start, and no GPU is rented for one."""

    def __init__(self, runpod: RunPod, clock: Clock, sessions: Sessions | None = None) -> None:
        self._runpod = runpod
        self._clock = clock
        self._sessions = sessions
        # Held while a start decides whether to rent, so two at once never rent two GPUs.
        self._starting = asyncio.Lock()
        self._note: _Note | None = None
        self._giving_up: asyncio.Task[None] | None = None

    async def start_session(self) -> SessionStart:
        """Answers at once with the mark the Phone keeps to follow the start: joining as a Guest the session starting or
        live, or else starting a new one, first ending any session's GPU left stopped."""
        async with self._starting:
            note = self._note
            if note is not None and await self._live_or_starting(note) is not None:
                return Starting(note.guest_mark)
            for left in await self._runpod.rented():
                if left.rented_for == SESSION and left.state == GpuState.STOPPED:
                    await self._runpod.end(left.gpu)
            note = _Note(secrets.token_urlsafe(32), secrets.token_urlsafe(32), await self._started_on_a_gpu())
            # The start before, if any, is over: its GPU is gone or stopped.
            if self._giving_up is not None:
                self._giving_up.cancel()
            self._note = note
            if isinstance(note.start, _OnItsGpu):
                self._giving_up = asyncio.create_task(self._given_up_unless_ready(note, note.start))
            return Starting(note.host_mark)

    async def start_progress(self, mark: str) -> StartProgress:
        """How the start of the session started last is going, for the Phone keeping `mark`: its way in once the
        session is ready, as the Host's for the Host mark. SessionGone for any other mark, or once its GPU is gone."""
        note = self._note
        if note is None or not any(hmac.compare_digest(mark, kept) for kept in (note.host_mark, note.guest_mark)):
            return SessionGone()
        if self._giving_up is not None and self._giving_up.done():
            # Watching the start failed, as when RunPod couldn't end its GPU: asking how it went fails with it.
            self._giving_up.result()
        if isinstance(note.start, StartFailed):
            return note.start
        gpu = await self._live_or_starting(note)
        if gpu is None:
            return SessionGone()
        sessions = self._sessions_gpus()
        if note.start.invite is None and gpu.state != GpuState.RUNNING:
            return GettingAGpu()
        invite = await self._ready(note.start)
        if invite is None:
            return SettingUp()
        if mark == note.guest_mark:
            return GuestWayIn(sessions.session_address, invite)
        answer = await sessions.ask(HOST_PASS_ASK, note.start.shared_secret)
        # The Host's Phone connects at the Session address, where every session's GPU is reached.
        return SettingUp() if answer is None else WayIn(sessions.session_address, answer.host_pass)

    async def _started_on_a_gpu(self) -> _OnItsGpu | StartFailed:
        """A new session's GPU on the cheapest free Card, with its Session app starting, or why there is none."""
        if self._sessions is None or self._sessions.gpus is None:
            return StartFailed("Sessions can't start yet. Please try again later.")
        session_gpus = self._sessions.gpus
        shared_secret = secrets.token_hex(32)
        gpu = await self._rent_on_the_cheapest_free_card(
            self._sessions.memory_gb,
            lambda card: session_gpus.start(card, GROUP, shared_secret, self._stop_at()),
        )
        if gpu is None:
            return StartFailed("No GPU is free right now.")
        return _OnItsGpu(gpu, shared_secret)

    async def carries_the_live_shared_secret(self, headers: Mapping[str, str]) -> bool:
        """Whether an ask that arrived with `headers` carries the Shared secret of the session starting or live."""
        note = self._note
        return (
            note is not None
            and isinstance(note.start, _OnItsGpu)
            and carries(note.start.shared_secret, headers)
            and await self._live_or_starting(note) is not None
        )

    async def _given_up_unless_ready(self, note: _Note, started: _OnItsGpu) -> None:
        """Ends the GPU of the session `note` is of, `started`, unless it is ready once the start limit has passed
        since it was rented, so it bills no more, and notes the start failed."""
        await self._clock.sleep(START_LIMIT.total_seconds())
        if await self._ready(started) is None:
            await self._runpod.end(started.gpu)
            note.start = StartFailed(f"The GPU didn't get ready in {START_LIMIT // timedelta(minutes=1)} minutes.")

    async def _ready(self, started: _OnItsGpu) -> str | None:
        """The invite of the session `started`, once it is ready, asking its GPU until it first answers."""
        if started.invite is None:
            answer = await self._sessions_gpus().ask(INVITE_ASK, started.shared_secret)
            started.invite = None if answer is None else answer.invite
        return started.invite

    async def _live_or_starting(self, note: _Note) -> RentedGpu | None:
        """The GPU of the session `note` is of while it is starting or live: rented, and not stopped."""
        if isinstance(note.start, StartFailed):
            return None
        gpu = note.start.gpu
        return next(
            (
                rented
                for rented in await self._runpod.rented()
                if rented.gpu == gpu and rented.state != GpuState.STOPPED
            ),
            None,
        )

    def _sessions_gpus(self) -> SessionGpus:
        # Only a session started on a GPU is asked anything, and none starts without Session GPUs.
        assert self._sessions is not None and self._sessions.gpus is not None
        return self._sessions.gpus

    async def rent_benchmark_job(
        self,
        job: BenchmarkJob,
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
