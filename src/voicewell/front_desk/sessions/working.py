import asyncio
import logging
from collections.abc import AsyncGenerator, Callable, Coroutine, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta

from voicewell.front_desk.credits import SessionCost
from voicewell.front_desk.database import SessionNumber
from voicewell.front_desk.sessions.cloudflare import Cloudflare
from voicewell.front_desk.sessions.kept import KeptSessions, Session
from voicewell.front_desk.sessions.life import (
    STAYS_AFTER_FAILING,
    AskedToEnd,
    Booting,
    Gone,
    GpuComesUp,
    GpuEnded,
    GpuNotListed,
    GpuRuns,
    Happened,
    Live,
    Loading,
    LogRead,
    NearlyReady,
    Over,
    Reached,
    Rented,
    RentFailed,
    Renting,
    RentRefused,
    Stage,
    TimePassed,
    ToldToEnd,
    is_unseen,
    its_gpu_may_go,
    next_look,
    tells_why_it_failed,
)
from voicewell.gpus import (
    ENDS_ITSELF_AFTER,
    SESSIONS,
    Card,
    GpuJob,
    Gpus,
    GpuState,
    HeldByRunPod,
    NoGpu,
    NoLog,
    RentedGpu,
)
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import CODE_PATH, SessionOrder
from voicewell.shared.settings import as_environment
from voicewell.shared.shipped import shipped_beside
from voicewell.shared.tasks import Failed, Work, first_done, tried
from voicewell.shared.web import key_header

log = logging.getLogger(__name__)

_SWEPT_EVERY = timedelta(hours=1)
_LOOKED_AT_AGAIN_AFTER = timedelta(seconds=10)
_SESSION_SCRIPT = shipped_beside(__file__, name="start.sh")


@dataclass(frozen=True)
class StartSettings:
    tunnel_token: str
    stays_seconds_after_failing: int


class Rentals:
    def __init__(self, gpus: Gpus, cloudflare: Cloudflare, clock: Clock, *, address: str) -> None:
        self._gpus = gpus
        self._cloudflare = cloudflare
        self._clock = clock
        self._front_desk_address = address

    async def rent(self, session: Session, why_not: Callable[[Card], str | None]) -> RentedGpu | NoGpu:
        tunnel_token = await tried(
            self._cloudflare.make_tunnel(session.name),
            if_it_fails=f"Cloudflare made no tunnel for session {session.number}, so it doesn't start",
        )
        if isinstance(tunnel_token, Failed):
            return NoGpu(None)

        order = SessionOrder(
            session_secret=session.secret,
            front_desk_address=self._front_desk_address,
            host_key=session.host_key,
            guest_key=session.guest_key,
            end_by=self._clock.now() + ENDS_ITSELF_AFTER,
            anthropic_api_key=HeldByRunPod.ANTHROPIC_KEY,
        )
        settings = {
            **as_environment(order),
            **as_environment(StartSettings(tunnel_token, int(STAYS_AFTER_FAILING.total_seconds()))),
        }
        job = GpuJob(
            session.name,
            code_address=self._front_desk_address + CODE_PATH,
            code_headers=key_header(session.secret),
            start_script=_SESSION_SCRIPT,
            settings=settings,
        )
        return await self._gpus.rent(job, why_not)

    def address(self, session: Session) -> str:
        return self._cloudflare.address(session.name)

    async def reaches(self, session: Session) -> bool:
        return await self._cloudflare.reaches(session.name)

    async def found(self, session: Session) -> RentedGpu | NoGpu:
        return await self._gpus.found(session.name)

    async def gpu_of(self, session: Session) -> RentedGpu | None:
        return await self._gpus.named(session.name)

    async def log_of(self, session: Session) -> str | NoLog:
        return await self._gpus.log(session.name)

    async def end(self, session: Session) -> None:
        await self._gpus.end(session.name)
        await self._remove_tunnel(session.name)

    async def end_strays(self, strays: Callable[[list[str]], list[str]]) -> None:
        for sweep in (self._sweep_gpus, self._sweep_tunnels):
            await tried(sweep(strays), if_it_fails="A sweep failed; the next still happens")

    async def _sweep_gpus(self, strays: Callable[[list[str]], list[str]]) -> None:
        for name in strays([gpu.name for gpu in await self._gpus.rented(SESSIONS)]):
            await self._gpus.end(name)

    async def _sweep_tunnels(self, strays: Callable[[list[str]], list[str]]) -> None:
        for name in strays(await self._cloudflare.tunnel_names()):
            await self._remove_tunnel(name)

    async def _remove_tunnel(self, name: str) -> None:
        await tried(
            self._cloudflare.remove_tunnel(name),
            if_it_fails=f"Cloudflare didn't remove the tunnel {name} and its address; the next sweep does",
        )


class Alarms:
    def __init__(self) -> None:
        self._of: dict[SessionNumber, asyncio.Event] = {}

    def begin(self, session: SessionNumber) -> asyncio.Event:
        self._of[session] = asyncio.Event()
        return self._of[session]

    def ring(self, session: SessionNumber) -> None:
        if session in self._of:
            self._of[session].set()

    def end(self, session: SessionNumber) -> None:
        del self._of[session]


class Working:
    def __init__(self, kept: KeptSessions, rentals: Rentals, clock: Clock, *, alarms: Alarms) -> None:
        self._kept = kept
        self._rentals = rentals
        self._clock = clock
        self._alarms = alarms
        self._up_since = clock.now()
        self._work = Work()

    @asynccontextmanager
    async def running(self) -> AsyncGenerator[None, None]:
        for session in self._kept.not_gone():
            self._see_through(session, self._look)
        self._work.start(self._sweep_regularly())
        try:
            yield
        finally:
            await self._work.stopped()

    def begin(self, session: Session) -> None:
        self._see_through(session, self._rent)

    def _see_through(self, session: Session, first: Callable[[Session], Coroutine[None, None, Stage]]) -> None:
        self._work.start(self._seen_through(session, first, self._alarms.begin(session.number)))

    async def _seen_through(
        self, session: Session, first: Callable[[Session], Coroutine[None, None, Stage]], alarm: asyncio.Event
    ) -> None:
        begun = await self._done_and_next_due(session, first)
        await self._until(self._clock.now() if begun is None else begun, alarm)
        while (again := await self._done_and_next_due(session, self._look)) is not None:
            await self._until(again, alarm)
        self._alarms.end(session.number)

    async def _done_and_next_due(
        self, session: Session, look: Callable[[Session], Coroutine[None, None, Stage]]
    ) -> datetime | None:
        stage = await tried(
            look(session), if_it_fails=f"A look at session {session.number} failed; the next still happens"
        )
        now = self._clock.now()
        again: datetime | None = now + _LOOKED_AT_AGAIN_AFTER
        if not isinstance(stage, Failed):
            again = next_look(stage, now, up_since=self._up_since)
        return again

    async def _until(self, moment: datetime, alarm: asyncio.Event) -> None:
        await first_done(self._clock.sleep(max(0, (moment - self._clock.now()).total_seconds())), alarm.wait())
        alarm.clear()

    async def _rent(self, session: Session) -> Stage:
        return self._answered(
            session,
            await self._rentals.rent(session, lambda card: self._kept.why_not_rent(session.number, card)),
        )

    def _answered(self, session: Session, rental: RentedGpu | NoGpu) -> Stage:
        match rental:
            case RentedGpu():
                log.info("Session %s is on the GPU %s, an %s", session.number, session.name, rental.card)
                cost = SessionCost(rental.card, rental.dollars_per_hour, rental.rented_at, ready_at=None, haiku=None)
                rented = self._changed(session, Rented(cost))
                if rental.state is not GpuState.RUNNING:
                    return rented
                return self._changed(session, _as_listed(rental, up_since=self._up_since))
            case NoGpu(why):
                return self._changed(session, RentFailed() if why is None else RentRefused(why))

    async def _look(self, session: Session) -> Stage:
        stage = self._changed(session, TimePassed(self._up_since))
        match stage:
            case Renting():
                return self._answered(session, await self._rentals.found(session))
            case NearlyReady():
                if await self._rentals.reaches(session):
                    return self._changed(session, Reached())
                return await self._look_at_its_gpu(session)
            case Booting() | Loading() | Live():
                return await self._look_at_its_gpu(session)
            case AskedToEnd() | ToldToEnd() | Gone():
                return stage
            case Over():
                return await self._end(session) if its_gpu_may_go(stage, self._clock.now()) else stage

    async def _look_at_its_gpu(self, session: Session) -> Stage:
        stage = self._kept.stage_of(session.number)
        if not is_unseen(stage, self._clock.now()):
            return stage
        await self._keep_start_log(session)
        return self._changed(session, _as_listed(await self._rentals.gpu_of(session), up_since=self._up_since))

    async def _end(self, session: Session) -> Stage:
        await self._keep_start_log(session)
        await self._rentals.end(session)
        return self._changed(session, GpuEnded())

    async def _keep_start_log(self, session: Session) -> None:
        if not tells_why_it_failed(self._kept.stage_of(session.number)):
            return
        if not isinstance(log := await self._rentals.log_of(session), NoLog):
            self._changed(session, LogRead(log))

    def _changed(self, session: Session, happened: Happened) -> Stage:
        return self._kept.change(session.number, happened)

    async def _sweep_regularly(self) -> None:
        while True:
            await self._rentals.end_strays(self._no_sessions)
            await self._clock.sleep(_SWEPT_EVERY.total_seconds())

    def _no_sessions(self, listed: Sequence[str]) -> list[str]:
        had = {session.name for session in self._kept.not_gone()}
        return [name for name in listed if name not in had]


def _as_listed(gpu: RentedGpu | None, *, up_since: datetime) -> GpuComesUp | GpuRuns | GpuNotListed:
    match None if gpu is None else gpu.state:
        case None | GpuState.STOPPED:
            return GpuNotListed(up_since)
        case GpuState.WAITING | GpuState.STARTING:
            return GpuComesUp()
        case GpuState.RUNNING:
            return GpuRuns()
