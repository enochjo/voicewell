import asyncio
from collections.abc import Collection, Coroutine
from datetime import UTC, datetime

from voicewell.gpus import ENDS_ITSELF_AFTER
from voicewell.session import Outside, Session
from voicewell.session.listener.fake import FakeListener
from voicewell.session.writer import Writer
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.desk_link import GuestKey, HostKey, SessionKey, SessionOrder, SessionSecret
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.shared.languages import LanguageCode
from voicewell.shared.tasks import started
from voicewell.shared.translator import NoTranslator
from voicewell.test_session.played_table.held_phone import HeldPhone

__all__ = ["HeldPhone", "Table", "an_order"]

_FAR_OFF = datetime(2100, 1, 1, tzinfo=UTC)


class Table:
    def __init__(
        self, listener: FakeListener, writer: Writer | NoTranslator, front_desk: FakeFrontDesk, *, clock: SteppedClock
    ) -> None:
        self.order = an_order(end_by=clock.now() + ENDS_ITSELF_AFTER)
        self._listener = listener
        self._clock = clock
        self._tasks: list[asyncio.Task[None]] = []
        outside = Outside(listener, writer, front_desk.reached_by_a_session(), clock)
        session = Session(outside, self.order.keys, end_by=self.order.end_by)
        self._web = session.web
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

    async def arrive(self, name: str, *, key: SessionKey, language: LanguageCode, clock_offset: float) -> HeldPhone:
        phone = HeldPhone(self._web, clock=self._clock, clock_offset=clock_offset, start=self._start)
        await phone.arrive(key=key, language=language)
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
        SessionSecret("session-secret"), front_desk_address, HostKey("host-key"), GuestKey("guest-key"), end_by, ""
    )
