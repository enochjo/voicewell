import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from voicewell.front_desk.database import SessionNumber
from voicewell.front_desk.sessions import life
from voicewell.front_desk.sessions.cloudflare import Cloudflare
from voicewell.front_desk.sessions.kept import KeptSessions, Session
from voicewell.front_desk.sessions.life import Gone, Leaving, Live, Over, Renting, SettingUp, Stage
from voicewell.gpus import SESSIONS, AnswerLost, Card, GpuJob, Gpus, GpuState, NoGpu, RentedGpu
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import SESSION_MEMORY_GB, SessionOrder

log = logging.getLogger(__name__)

SWEPT_EVERY = timedelta(hours=1)
LOOKED_AT_AGAIN_AFTER = timedelta(seconds=10)
START_SCRIPT = (Path(__file__).parent / "start.sh").read_text()


@dataclass(frozen=True)
class GivenToSessions:
    front_desk_address: str
    anthropic_api_key: str
    hf_token: str


class Rentals:
    def __init__(self, gpus: Gpus, cloudflare: Cloudflare, clock: Clock, given: GivenToSessions) -> None:
        self._gpus = gpus
        self._cloudflare = cloudflare
        self._clock = clock
        self._given = given

    async def rent(self, session: Session, why_not: Callable[[Card], str | None]) -> RentedGpu | NoGpu | AnswerLost:
        try:
            tunnel_token = await self._cloudflare.make_tunnel(session.name)
        except Exception:
            log.exception("Cloudflare made no tunnel for session %s, so it doesn't start", session.number)
            return NoGpu(life.DID_NOT_START)

        def environment(_card: Card) -> dict[str, str]:
            order = SessionOrder(
                session_secret=session.secret,
                front_desk_address=self._given.front_desk_address,
                host_key=session.host_key,
                guest_key=session.guest_key,
                end_by=self._clock.now() + life.ENDS_ITSELF_AFTER,
                anthropic_api_key=self._given.anthropic_api_key,
                hf_token=self._given.hf_token,
            )
            return order.environment() | {"TUNNEL_TOKEN": tunnel_token}

        return await self._gpus.rent(GpuJob(session.name, SESSION_MEMORY_GB, START_SCRIPT, environment), why_not)

    def address(self, session: Session) -> str:
        return self._cloudflare.address(session.name)

    async def reaches(self, session: Session) -> bool:
        return await self._cloudflare.reaches(session.name)

    async def gpu_of(self, session: Session) -> RentedGpu | None:
        return await self._gpus.named(session.name)

    async def log_of(self, session: Session) -> str | None:
        return await self._gpus.log(session.name)

    async def end(self, session: Session) -> None:
        await self._gpus.end(session.name)
        await self._cloudflare.remove_tunnel(session.name)

    async def end_strays(self, strays: Callable[[list[str]], list[str]]) -> None:
        for sweep in (self._sweep_gpus, self._sweep_tunnels):
            try:
                await sweep(strays)
            except Exception:
                log.exception("A sweep failed; the next still happens")

    async def _sweep_gpus(self, strays: Callable[[list[str]], list[str]]) -> None:
        rented = [gpu.name for gpu in await self._gpus.rented() if gpu.name.startswith(SESSIONS)]
        for name in strays(rented):
            await self._gpus.end(name)

    async def _sweep_tunnels(self, strays: Callable[[list[str]], list[str]]) -> None:
        for name in strays(await self._cloudflare.tunnel_names()):
            await self._cloudflare.remove_tunnel(name)


class Working:
    def __init__(self, kept: KeptSessions, rentals: Rentals, clock: Clock) -> None:
        self._kept = kept
        self._rentals = rentals
        self._clock = clock
        self._up_since = clock.now()
        self._tasks: dict[SessionNumber, tuple[asyncio.Task[None], asyncio.Event]] = {}

    @asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        for session in self._kept.not_gone():
            self._see_through(session, self._look)
        sweeping = asyncio.create_task(self._sweep_regularly())
        try:
            yield
        finally:
            tasks = [sweeping, *(task for task, _ in self._tasks.values())]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    def begin(self, session: Session) -> None:
        self._see_through(session, self._rent)

    def wake(self, session: SessionNumber) -> None:
        if session in self._tasks:
            self._tasks[session][1].set()

    def _see_through(self, session: Session, first: Callable[[Session], Coroutine[None, None, Stage]]) -> None:
        woken = asyncio.Event()

        async def seen_through() -> None:
            do = first
            while True:
                woken.clear()
                try:
                    stage = await do(session)
                    next_look = life.next_look(stage, self._clock.now(), self._up_since)
                except Exception:
                    log.exception("A look at session %s failed; the next still happens", session.number)
                    next_look = self._clock.now() + LOOKED_AT_AGAIN_AFTER
                else:
                    if isinstance(stage, Gone):
                        del self._tasks[session.number]
                        return
                do = self._look
                await self._until(next_look, woken)

        self._tasks[session.number] = (asyncio.create_task(seen_through()), woken)

    async def _until(self, moment: datetime, woken: asyncio.Event) -> None:
        waits = [
            asyncio.ensure_future(self._clock.sleep(max(0, (moment - self._clock.now()).total_seconds()))),
            asyncio.ensure_future(woken.wait()),
        ]
        try:
            await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for wait in waits:
                wait.cancel()

    async def _rent(self, session: Session) -> Stage:
        rental = await self._rentals.rent(session, lambda card: self._kept.why_not_rent(session.number, card))
        match rental:
            case RentedGpu():
                log.info("Session %s is on the GPU %s, an %s", session.number, session.name, rental.card)
                return self._changed(session, lambda stage, now: life.rented(stage, now, rental))
            case NoGpu(why):
                return self._changed(session, lambda stage, now: life.not_rented(stage, now, why))
            case AnswerLost():
                return self._changed(session, life.answer_lost)

    async def _look(self, session: Session) -> Stage:
        stage = self._changed(session, lambda stage, now: life.time_passed(stage, now, self._up_since))
        match stage:
            case Renting():
                found = await self._rentals.gpu_of(session)
                if found is not None:
                    return self._changed(session, lambda stage, now: life.rented(stage, now, found))
            case SettingUp() | Live():
                is_calling_in = isinstance(stage, SettingUp) and stage.got_to == "calling_in"
                if is_calling_in and await self._rentals.reaches(session):
                    return self._changed(session, life.reached)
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
            return self._changed(session, lambda stage, now: life.not_listed(stage, now, self._up_since))
        return self._changed(session, lambda stage, now: life.listed(stage, now, gpu.state))

    async def _end(self, session: Session, over: Over) -> Stage:
        if over.cost is not None and over.cost.ready_at is None:
            await self._keep_start_log(session)
        await self._rentals.end(session)
        return self._changed(session, life.gone)

    async def _keep_start_log(self, session: Session) -> None:
        if (logged := await self._rentals.log_of(session)) is not None:
            self._kept.keep_start_log(session.number, logged)

    def _changed(self, session: Session, decide: Callable[[Stage, datetime], Stage]) -> Stage:
        return self._kept.change(session.number, decide).stage

    async def _sweep_regularly(self) -> None:
        while True:
            await self._rentals.end_strays(self._no_sessions)
            await self._clock.sleep(SWEPT_EVERY.total_seconds())

    def _no_sessions(self, listed: list[str]) -> list[str]:
        had = {session.name for session in self._kept.not_gone()}
        return [name for name in listed if name not in had]
