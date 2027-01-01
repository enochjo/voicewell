import asyncio
import logging
from collections.abc import AsyncGenerator, Callable, Coroutine, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from voicewell.front_desk.credits import Tabs
from voicewell.front_desk.ids import SessionNumber
from voicewell.front_desk.sessions import life
from voicewell.front_desk.sessions.cloudflare import Cloudflare
from voicewell.front_desk.sessions.kept import KeptSessions, Session
from voicewell.front_desk.sessions.life import Gone, Leaving, Live, Over, Renting, SettingUp, Stage
from voicewell.gpus import (
    ENDS_ITSELF_AFTER,
    SESSIONS,
    Card,
    GpuJob,
    GpuNeeds,
    Gpus,
    GpuState,
    HeldByRunPod,
    NoGpu,
    RentedGpu,
)
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import CODE_PATH, SessionOrder, secret_header
from voicewell.shared.settings import as_environment
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.tasks import Work, first_done, tried

log = logging.getLogger(__name__)

_SWEPT_EVERY = timedelta(hours=1)
_LOOKED_AT_AGAIN_AFTER = timedelta(seconds=10)
_START_SCRIPT = (Path(__file__).parent / "start.sh").read_text()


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
        if tunnel_token is None:
            return NoGpu(None)

        order = SessionOrder(
            session_secret=session.secret,
            front_desk_address=self._front_desk_address,
            host_key=session.keys.host_key,
            guest_key=session.keys.guest_key,
            end_by=self._clock.now() + ENDS_ITSELF_AFTER,
            anthropic_api_key=HeldByRunPod.ANTHROPIC_KEY,
        )
        settings = {
            **as_environment(order),
            **as_environment(session.speech_models),
            **as_environment(StartSettings(tunnel_token, int(life.STAYS_AFTER_FAILING.total_seconds()))),
        }
        job = GpuJob(
            session.name,
            _needs(session.speech_models),
            code_address=self._front_desk_address + CODE_PATH,
            code_headers=secret_header(session.secret),
            start_script=_START_SCRIPT,
            settings=settings,
        )
        return await self._gpus.rent(job, why_not)

    async def cards_for(self, each: Sequence[SpeechModels]) -> list[list[Card]]:
        return await self._gpus.cards_for([_needs(speech_models) for speech_models in each])

    def address(self, session: Session) -> str:
        return self._cloudflare.address(session.name)

    async def reaches(self, session: Session) -> bool:
        return await self._cloudflare.reaches(session.name)

    async def found(self, session: Session) -> RentedGpu | NoGpu:
        return await self._gpus.found(session.name)

    async def gpu_of(self, session: Session) -> RentedGpu | None:
        return await self._gpus.named(session.name)

    async def log_of(self, session: Session) -> str | None:
        return await self._gpus.log(session.name)

    async def end(self, session: Session) -> None:
        await self._gpus.end(session.name)
        await self._cloudflare.remove_tunnel(session.name)

    async def end_strays(self, strays: Callable[[list[str]], list[str]]) -> None:
        for sweep in (self._sweep_gpus, self._sweep_tunnels):
            await tried(sweep(strays), if_it_fails="A sweep failed; the next still happens")

    async def _sweep_gpus(self, strays: Callable[[list[str]], list[str]]) -> None:
        for name in strays([gpu.name for gpu in await self._gpus.rented(SESSIONS)]):
            await self._gpus.end(name)

    async def _sweep_tunnels(self, strays: Callable[[list[str]], list[str]]) -> None:
        for name in strays(await self._cloudflare.tunnel_names()):
            await self._cloudflare.remove_tunnel(name)


def _needs(speech_models: SpeechModels) -> GpuNeeds:
    return GpuNeeds(speech_models.memory_gb, speech_models.disk_gb)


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
    def __init__(self, kept: KeptSessions, rentals: Rentals, clock: Clock, *, alarms: Alarms, tabs: Tabs) -> None:
        self._kept = kept
        self._tabs = tabs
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
        alarm = self._alarms.begin(session.number)

        async def seen_through() -> None:
            do = first
            while True:
                alarm.clear()
                stage = await tried(
                    do(session), if_it_fails=f"A look at session {session.number} failed; the next still happens"
                )
                if isinstance(stage, Gone):
                    self._alarms.end(session.number)
                    return
                do, now = self._look, self._clock.now()
                again = now + _LOOKED_AT_AGAIN_AFTER
                await self._until(
                    again if stage is None else life.next_look(stage, now, up_since=self._up_since), alarm
                )

        self._work.start(seen_through())

    async def _until(self, moment: datetime, alarm: asyncio.Event) -> None:
        await first_done(self._clock.sleep(max(0, (moment - self._clock.now()).total_seconds())), alarm.wait())

    async def _rent(self, session: Session) -> Stage:
        return self._answered(
            session,
            await self._rentals.rent(session, lambda card: self._kept.why_not_rent(session.number, card)),
        )

    def _answered(self, session: Session, rental: RentedGpu | NoGpu) -> Stage:
        match rental:
            case RentedGpu():
                log.info("Session %s is on the GPU %s, an %s", session.number, session.name, rental.card)
                return self._changed(session, life.Rented(rental))
            case NoGpu(why):
                return self._changed(session, life.NotRented(why))

    async def _look(self, session: Session) -> Stage:
        stage = self._changed(session, life.TimePassed(self._up_since, session.speech_models))
        match stage:
            case Renting():
                return self._answered(session, await self._rentals.found(session))
            case SettingUp() | Live():
                is_calling_in = isinstance(stage, SettingUp) and stage.got_to == "calling_in"
                if is_calling_in and await self._rentals.reaches(session):
                    return self._changed(session, life.Reached())
                if life.unseen(stage, self._clock.now()):
                    return await self._look_at_its_gpu(session, stage)
            case Leaving() | Gone():
                pass
            case Over():
                if self._clock.now() >= stage.gpu_until:
                    return await self._end(session, stage)
        return stage

    async def _look_at_its_gpu(self, session: Session, stage: SettingUp | Live) -> Stage:
        if isinstance(stage, SettingUp):
            await self._keep_start_log(session)
        gpu = await self._rentals.gpu_of(session)
        if gpu is None or gpu.state is GpuState.STOPPED:
            return self._changed(session, life.GpuNotListed(self._up_since))
        return self._changed(session, life.GpuListed(gpu.state))

    async def _end(self, session: Session, over: Over) -> Stage:
        if over.live_at is None and self._tabs.card_of(session.number) is not None:
            await self._keep_start_log(session)
        await self._rentals.end(session)
        return self._changed(session, life.GpuEnded())

    async def _keep_start_log(self, session: Session) -> None:
        if (logged := await self._rentals.log_of(session)) is not None:
            self._kept.keep_start_log(session.number, logged)

    def _changed(self, session: Session, happened: life.Happened) -> Stage:
        return self._kept.change(session.number, happened).stage

    async def _sweep_regularly(self) -> None:
        while True:
            await self._rentals.end_strays(self._no_sessions)
            await self._clock.sleep(_SWEPT_EVERY.total_seconds())

    def _no_sessions(self, listed: Sequence[str]) -> list[str]:
        had = {session.name for session in self._kept.not_gone()}
        return [name for name in listed if name not in had]
