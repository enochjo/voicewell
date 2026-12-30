import asyncio
import logging
from collections.abc import AsyncGenerator, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial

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
    ToRent,
    is_unseen,
    its_gpu_may_go,
    next_look,
    tells_why_it_failed,
)
from voicewell.gpus import (
    ANTHROPIC_KEY_HELD,
    ENDS_ITSELF_AFTER,
    SESSIONS,
    GpuJob,
    Gpus,
    GpuState,
    MayEnd,
    NoGpu,
    NoLog,
    RentedGpu,
)
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import CODE_PATH, SessionOrder
from voicewell.shared.keys import Key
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
    tunnel_token: Key
    stays_seconds_after_failing: int


class Rentals:
    def __init__(self, gpus: Gpus, cloudflare: Cloudflare, clock: Clock, *, address: str) -> None:
        self._gpus = gpus
        self._cloudflare = cloudflare
        self._clock = clock
        self._front_desk_address = address

    async def rent(self, session: Session, kept: KeptSessions) -> RentedGpu | NoGpu | None:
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
            anthropic_api_key=ANTHROPIC_KEY_HELD,
        )
        settings = {
            **as_environment(order),
            **as_environment(StartSettings(tunnel_token, int(STAYS_AFTER_FAILING.total_seconds()))),
        }
        job = GpuJob(
            code_address=self._front_desk_address + CODE_PATH,
            code_headers=key_header(session.secret),
            start_script=_SESSION_SCRIPT,
            settings=settings,
        )
        may = kept.may_rent(session)
        if may is None:
            return None
        return await self._gpus.rent(may, job, partial(kept.why_not_rent, session.number))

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

    async def end(self, may: MayEnd) -> GpuEnded:
        await self._gpus.end(may)
        await self._remove_tunnel(may)
        return GpuEnded()

    async def end_strays(self, strays: Callable[[Sequence[str]], Sequence[MayEnd]]) -> None:
        for sweep in (self._sweep_gpus, self._sweep_tunnels):
            await tried(sweep(strays), if_it_fails="A sweep failed; the next still happens")

    async def _sweep_gpus(self, strays: Callable[[Sequence[str]], Sequence[MayEnd]]) -> None:
        for may in strays([gpu.name for gpu in await self._gpus.rented(SESSIONS)]):
            await self._gpus.end(may)

    async def _sweep_tunnels(self, strays: Callable[[Sequence[str]], Sequence[MayEnd]]) -> None:
        for may in strays(await self._cloudflare.tunnel_names()):
            await self._remove_tunnel(may)

    async def _remove_tunnel(self, may: MayEnd) -> None:
        await tried(
            self._cloudflare.remove_tunnel(may.gpu),
            if_it_fails=f"Cloudflare didn't remove the tunnel {may.gpu} and its address; the next sweep does",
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
            self.begin(session)
        self._work.start(self._sweep_regularly())
        try:
            yield
        finally:
            await self._work.stopped()

    def begin(self, session: Session) -> None:
        self._work.start(self._seen_through(session, self._alarms.begin(session.number)))

    async def _seen_through(self, session: Session, alarm: asyncio.Event) -> None:
        while (again := await self._done_and_next_due(session)) is not None:
            await self._until(again, alarm)
        self._alarms.end(session.number)

    async def _done_and_next_due(self, session: Session) -> datetime | None:
        stage = await tried(
            self._look(session), if_it_fails=f"A look at session {session.number} failed; the next still happens"
        )
        now = self._clock.now()
        again: datetime | None = now + _LOOKED_AT_AGAIN_AFTER
        if not isinstance(stage, Failed):
            again = next_look(stage, now, up_since=self._up_since)
        return again

    async def _until(self, moment: datetime, alarm: asyncio.Event) -> None:
        await first_done(self._clock.sleep(max(timedelta(), moment - self._clock.now())), alarm.wait())
        alarm.clear()

    def _answered(self, session: Session, rental: RentedGpu | NoGpu | None) -> Stage:
        match rental:
            case None:
                return self._kept.stage_of(session.number)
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
            case ToRent():
                return self._answered(session, await self._rentals.rent(session, self._kept))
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
                may = its_gpu_may_go(stage, self._clock.now(), session.name)
                return stage if may is None else await self._end(session, may)

    async def _look_at_its_gpu(self, session: Session) -> Stage:
        stage = self._kept.stage_of(session.number)
        if not is_unseen(stage, self._clock.now()):
            return stage
        await self._keep_start_log(session)
        return self._changed(session, _as_listed(await self._rentals.gpu_of(session), up_since=self._up_since))

    async def _end(self, session: Session, may: MayEnd) -> Stage:
        await self._keep_start_log(session)
        return self._changed(session, await self._rentals.end(may))

    async def _keep_start_log(self, session: Session) -> None:
        if not tells_why_it_failed(self._kept.stage_of(session.number)):
            return
        if not isinstance(log := await self._rentals.log_of(session), NoLog):
            self._changed(session, LogRead(log))

    def _changed(self, session: Session, happened: Happened) -> Stage:
        return self._kept.change(session.number, happened)

    async def _sweep_regularly(self) -> None:
        while True:
            await self._rentals.end_strays(self._strays)
            await self._clock.sleep(_SWEPT_EVERY)

    def _strays(self, listed: Sequence[str]) -> Sequence[MayEnd]:
        may_go = map(self._kept.stray_may_go, listed)
        return tuple(may for may in may_go if may is not None)


def _as_listed(gpu: RentedGpu | None, *, up_since: datetime) -> GpuComesUp | GpuRuns | GpuNotListed:
    match None if gpu is None else gpu.state:
        case None | GpuState.STOPPED:
            return GpuNotListed(up_since)
        case GpuState.WAITING | GpuState.STARTING:
            return GpuComesUp()
        case GpuState.RUNNING:
            return GpuRuns()
