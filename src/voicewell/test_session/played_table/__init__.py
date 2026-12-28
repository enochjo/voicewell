import asyncio
import contextlib
from collections.abc import AsyncGenerator, Coroutine

from starlette.applications import Starlette

from voicewell.gpus import ENDS_ITSELF_AFTER
from voicewell.session import Outside, Session
from voicewell.session.config import shipped_config
from voicewell.session.hearing.listener.fake import FakeListener
from voicewell.session.phones.captions.writer import Writer
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.desk_link import FrontDesk, GuestKey, HostKey, SessionOrder
from voicewell.test_session.played_table.phone import IN_STEP, Mic, NotLetIn, Phone, SimulatedPhone

__all__ = ["IN_STEP", "Mic", "NotLetIn", "Phone", "SimulatedPhone", "Table", "an_order", "table"]


class Table:
    def __init__(
        self,
        listener: FakeListener,
        writer: Writer,
        front_desk: FrontDesk,
        *,
        clock: SteppedClock,
        start: "_Starting",
    ) -> None:
        self.order = an_order(clock)
        self._listener = listener
        self._clock = clock
        self._start = start
        self._phones: dict[str, Phone] = {}
        session = Session(Outside(listener, writer, front_desk, clock), self.order, shipped_config())
        self._web = Starlette(routes=session.routes)
        self._running = start(session.run())

    @property
    def now(self) -> float:
        return self._clock.elapsed()

    @property
    def over(self) -> bool:
        return self._running.done()

    async def arrive(self, name: str, *, key: str, simulated: SimulatedPhone) -> Phone:
        assert name not in self._phones, f"a Phone named {name} has arrived already"
        phone = Phone(name, simulated, self._web, clock=self._clock, start=self._start)
        await phone.arrive(key)
        self._listener.knows(name, audio_key=phone.screen.audio_key)
        self._phones[name] = phone
        return phone

    async def play_for(self, seconds: float) -> None:
        await self._clock.run_on(seconds)

    async def ended(self) -> None:
        await self._clock.run_until(asyncio.shield(self._running))


@contextlib.asynccontextmanager
async def table(
    listener: FakeListener, writer: Writer, front_desk: FrontDesk, *, clock: SteppedClock
) -> AsyncGenerator[Table, None]:
    try:
        async with _starting() as start:
            yield Table(listener, writer, front_desk, clock=clock, start=start)
    except BaseExceptionGroup as failed:
        match failed.exceptions:
            case (alone,):
                raise alone from None
            case _:
                raise


def an_order(clock: SteppedClock) -> SessionOrder:
    end_by = clock.now() + ENDS_ITSELF_AFTER
    return SessionOrder(
        "session-secret", "https://front-desk.played", HostKey("host-key"), GuestKey("guest-key"), end_by, "", ""
    )


class _Starting:
    def __init__(self, group: asyncio.TaskGroup) -> None:
        self._group = group
        self._tasks: list[asyncio.Task[None]] = []

    def __call__(self, work: Coroutine[object, object, None]) -> asyncio.Task[None]:
        task = self._group.create_task(work)
        self._tasks.append(task)
        return task

    def cancel_all(self) -> None:
        for task in self._tasks:
            task.cancel()


@contextlib.asynccontextmanager
async def _starting() -> AsyncGenerator[_Starting, None]:
    async with asyncio.TaskGroup() as group:
        start = _Starting(group)
        try:
            yield start
        finally:
            start.cancel_all()
