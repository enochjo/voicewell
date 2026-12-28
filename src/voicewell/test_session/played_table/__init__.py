import asyncio
from collections.abc import Collection, Coroutine
from datetime import UTC, datetime

from starlette.applications import Starlette

from voicewell.gpus import ENDS_ITSELF_AFTER
from voicewell.session import Outside, Session
from voicewell.session.captions.writer import Writer
from voicewell.session.hearing.listener.fake import FakeListener
from voicewell.session.messages import Arrived
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.desk_link import FrontDesk, GuestKey, HostKey, SessionOrder
from voicewell.shared.tasks import started
from voicewell.test_session.played_table.phone import Phone

__all__ = ["Phone", "Table", "an_order"]

_FAR_OFF = datetime(2100, 1, 1, tzinfo=UTC)


class Table:
    def __init__(self, listener: FakeListener, writer: Writer, front_desk: FrontDesk, *, clock: SteppedClock) -> None:
        self.order = an_order(end_by=clock.now() + ENDS_ITSELF_AFTER)
        self._listener = listener
        self._clock = clock
        self._tasks: list[asyncio.Task[None]] = []
        session = Session(Outside(listener, writer, front_desk, clock), self.order)
        self._web = Starlette(routes=session.routes)
        self._running = self._start(session.run())

    @property
    def now(self) -> float:
        return self._clock.elapsed()

    @property
    def over(self) -> bool:
        return self._running.done()

    @property
    def tasks(self) -> Collection[asyncio.Task[None]]:
        return self._tasks

    async def arrive(self, name: str, *, key: str, clock_offset: float) -> Phone:
        phone = Phone(self._web, clock=self._clock, clock_offset=clock_offset, start=self._start)
        await phone.say(Arrived(key))
        assert not phone.left, f"the session didn't let {name} in"
        self._listener.knows(name, audio_key=phone.screen.audio_key)
        return phone

    async def play_for(self, seconds: float) -> None:
        await self._clock.run_on(seconds)

    async def ended(self) -> None:
        await self._clock.run_until(asyncio.shield(self._running))

    def _start(self, work: Coroutine[object, object, None]) -> asyncio.Task[None]:
        task = started(work)
        self._tasks.append(task)
        return task


def an_order(*, end_by: datetime = _FAR_OFF, front_desk_address: str = "https://front-desk.played") -> SessionOrder:
    return SessionOrder(
        "session-secret", front_desk_address, HostKey("host-key"), GuestKey("guest-key"), end_by, "", ""
    )
