"""All the waiting that sessions need: one task for each, which rents its GPU, looks after it and sees both it and its tunnel
gone, and an hourly sweep of what no session has. What each wait brought is decided on only after it, in `change`."""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from voicewell.front_desk.credits.tabs import Tabs
from voicewell.front_desk.database import SessionNumber
from voicewell.front_desk.sessions import life
from voicewell.front_desk.sessions.cloudflare import Cloudflare
from voicewell.front_desk.sessions.kept import KeptSessions, Session
from voicewell.front_desk.sessions.life import Gone, Leaving, Live, Over, Renting, SettingUp, Stage
from voicewell.gpus import SESSIONS, AnswerLost, Card, GpuJob, Gpus, GpuState, NoGpu, RentedGpu
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import SESSION_MEMORY_GB, SessionOrder

log = logging.getLogger(__name__)

# How often what no session has is swept up. Guessed.
SWEPT_EVERY = timedelta(hours=1)
# How long until a session is looked at again when a look failed, as when RunPod doesn't answer. Guessed.
LOOKED_AT_AGAIN_AFTER = timedelta(seconds=10)
START_SCRIPT = (Path(__file__).parent / "start.sh").read_text()


@dataclass(frozen=True)
class GivenToSessions:
    """What every session is started with: where it reaches the Front desk, and its keys to Anthropic and Hugging Face."""

    front_desk_address: str
    anthropic_api_key: str
    hf_token: str


class Working:
    """Sees every session in `kept` through until it is gone, for as long as it is `running`."""

    def __init__(
        self, kept: KeptSessions, tabs: Tabs, gpus: Gpus, cloudflare: Cloudflare, clock: Clock, given: GivenToSessions
    ) -> None:
        self._kept = kept
        self._tabs = tabs
        self._gpus = gpus
        self._cloudflare = cloudflare
        self._clock = clock
        self._given = given
        self._up_since = clock.now()
        # Each session's task, and what is set to have it looked at at once.
        self._tasks: dict[SessionNumber, tuple[asyncio.Task[None], asyncio.Event]] = {}

    @asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        """Until the block ends, sees to every session, those from before a restart too, and sweeps up."""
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
        """Rents the new `session` its GPU, which nothing else ever does, and sees it through."""
        self._see_through(session, self._rent)

    def wake(self, session: SessionNumber) -> None:
        """Has `session`, which just changed, looked at at once, but never cuts short what is being done for it."""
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
        """Makes the new `session` its tunnel and rents it its GPU, once: asked again, RunPod may rent a second."""
        try:
            tunnel_token = await self._cloudflare.make_tunnel(session.name)
        except Exception:
            log.exception("Cloudflare made no tunnel for session %s, so it doesn't start", session.number)
            return self._changed(session, lambda stage, now: life.not_rented(stage, now, life.DID_NOT_START))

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
            # The tunnel's program reads its token by this name (start.sh).
            return order.environment() | {"TUNNEL_TOKEN": tunnel_token}

        def why_not(card: Card) -> str | None:
            if not isinstance(self._kept.numbered(session.number).stage, Renting):
                return "Its start was cancelled."
            return self._tabs.too_dear(session.number, card.dollars_per_hour)

        rental = await self._gpus.rent(GpuJob(session.name, SESSION_MEMORY_GB, START_SCRIPT, environment), why_not)
        match rental:
            case RentedGpu():
                log.info("Session %s is on the GPU %s, an %s", session.number, session.name, rental.card)
                return self._changed(session, lambda stage, now: life.rented(stage, now, rental))
            case NoGpu(why):
                return self._changed(session, lambda stage, now: life.not_rented(stage, now, why))
            case AnswerLost():
                return self._changed(session, life.answer_lost)

    async def _look(self, session: Session) -> Stage:
        """Does what is due for `session`, and answers how it then stands. Raises RunPodFailed when RunPod doesn't answer."""
        stage = self._changed(session, lambda stage, now: life.time_passed(stage, now, self._up_since))
        match stage:
            case Renting():
                found = await self._gpus.named(session.name)
                if found is not None:
                    return self._changed(session, lambda stage, now: life.rented(stage, now, found))
            case SettingUp() | Live():
                if isinstance(stage, SettingUp) and stage.got_to == "calling_in":
                    if await self._cloudflare.reaches(session.name):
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
            # At each look, as RunPod deletes a GPU, and its log with it, soon after its start fails.
            await self._keep_start_log(session)
        gpu = await self._gpus.named(session.name)
        if gpu is None or gpu.state is GpuState.STOPPED:
            return self._changed(session, lambda stage, now: life.not_listed(stage, now, self._up_since))
        return self._changed(session, lambda stage, now: life.listed(stage, now, gpu.state))

    async def _end(self, session: Session, over: Over) -> Stage:
        """Ends the GPU of `session`, if it has one, then its tunnel, which Cloudflare removes only once unused."""
        if over.cost is not None and over.cost.ready_at is None:
            await self._keep_start_log(session)
        await self._gpus.end(session.name)
        await self._cloudflare.remove_tunnel(session.name)
        return self._changed(session, life.gone)

    async def _keep_start_log(self, session: Session) -> None:
        if (logged := await self._gpus.log(session.name)) is not None:
            self._kept.keep_start_log(session.number, logged)

    def _changed(self, session: Session, decide: Callable[[Stage, datetime], Stage]) -> Stage:
        return self._kept.change(session.number, decide).stage

    async def _sweep_regularly(self) -> None:
        while True:
            for sweep in (self._sweep_gpus, self._sweep_tunnels):
                try:
                    await sweep()
                except Exception:
                    log.exception("A sweep failed; the next still happens")
            await self._clock.sleep(SWEPT_EVERY.total_seconds())

    async def _sweep_gpus(self) -> None:
        """Ends every session's GPU that no session has, such as one rented long after its rental's answer was lost."""
        rented = [gpu.name for gpu in await self._gpus.rented() if gpu.name.startswith(SESSIONS)]
        for name in self._no_sessions(rented):
            await self._gpus.end(name)

    async def _sweep_tunnels(self) -> None:
        """Removes every tunnel no session has, such as one Cloudflare failed to remove."""
        for name in self._no_sessions(await self._cloudflare.tunnel_names()):
            await self._cloudflare.remove_tunnel(name)

    def _no_sessions(self, listed: list[str]) -> list[str]:
        """Which of the names `listed` no session has. Each session is written down before anything gets its name."""
        had = {session.name for session in self._kept.not_gone()}
        return [name for name in listed if name not in had]
