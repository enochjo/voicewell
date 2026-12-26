import asyncio
import contextlib
import dataclasses
from collections.abc import AsyncGenerator, Callable, Coroutine, Mapping
from dataclasses import dataclass

from starlette.applications import Starlette

from voicewell.gpus import ENDS_ITSELF_AFTER
from voicewell.played_table.phone import (
    IN_STEP,
    MIC_RATE,
    Mic,
    NotLetIn,
    Phone,
    Received,
    SimulatedPhone,
    follow_bubbles,
)
from voicewell.session import HowPlayed, Outside, Session, SessionEvent
from voicewell.session.bubbles.translator import MeteredTranslator, ToTranslate, Translation, Translator
from voicewell.session.transcript import Line, TranscriptChange
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.desk_link import GuestKey, HaikuUse, HostKey, SessionOrder

__all__ = [
    "IN_STEP",
    "MIC_RATE",
    "AnsweredAfter",
    "Happened",
    "MeteredAnsweredAfter",
    "Mic",
    "NotLetIn",
    "Phone",
    "Played",
    "Received",
    "SessionEvent",
    "SimulatedPhone",
    "Table",
    "Watching",
    "an_order",
    "follow_bubbles",
    "table",
]


@dataclass(frozen=True)
class Happened:
    at: float
    event: SessionEvent


@dataclass(frozen=True)
class Played:
    happened: tuple[Happened, ...]
    received: Mapping[str, tuple[Received, ...]]

    @property
    def saved(self) -> tuple[Line, ...]:
        lines: dict[int, Line] = {}
        for change in (each.event for each in self.happened if isinstance(each.event, TranscriptChange)):
            for moved in change.moved:
                for line_id in moved.lines:
                    if line_id in lines:
                        lines[line_id] = dataclasses.replace(lines[line_id], voice=moved.voice)
            lines |= {line.id: line for line in change.lines if line.saved}
        return tuple(lines.values())


class Watching:
    keeps = True

    def __init__(self, clock: SteppedClock) -> None:
        self._clock = clock
        self.happened: list[Happened] = []

    def now(self) -> float:
        return self._clock.elapsed()

    def saw(self, event: SessionEvent) -> None:
        self.happened.append(Happened(self.now(), event))


class Table:
    def __init__(
        self,
        outside: Outside,
        how: HowPlayed,
        clock: SteppedClock,
        *,
        start: "_Starting",
    ) -> None:
        self.order = an_order(clock)
        self._clock = clock
        self._start = start
        self._watching = Watching(clock)
        self._phones: dict[str, Phone] = {}
        self._session = Session(outside, self.order, how, watcher=self._watching)
        self._web = Starlette(routes=self._session.routes)
        self._running = start(self._session.run())

    @property
    def now(self) -> float:
        return self._watching.now()

    @property
    def over(self) -> bool:
        return self._running.done()

    @property
    def played(self) -> Played:
        received = {name: tuple(phone.received) for name, phone in self._phones.items()}
        return Played(tuple(self._watching.happened), received)

    async def arrive(self, name: str, *, key: str, simulated: SimulatedPhone) -> Phone:
        assert name not in self._phones, f"a Phone named {name} has arrived already"
        phone = Phone(name, simulated, self._web, clock=self._clock, start=self._start)
        await phone.arrive(key)
        self._phones[name] = phone
        return phone

    async def play_for(self, seconds: float) -> None:
        await self._clock.run_on(seconds)

    async def caught_up(self) -> None:
        await self._clock.run_until(self._session.caught_up())

    async def ended(self) -> None:
        await self._clock.run_until(asyncio.shield(self._running))


@contextlib.asynccontextmanager
async def table(outside: Callable[[SteppedClock], Outside], how: HowPlayed) -> AsyncGenerator[Table, None]:
    clock = SteppedClock.settling()
    try:
        async with _starting() as start:
            yield Table(outside(clock), how, clock, start=start)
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


class AnsweredAfter:
    def __init__(self, seconds: float, translator: Translator, clock: SteppedClock) -> None:
        self._seconds = seconds
        self._translator = translator
        self._clock = clock

    async def translate(self, request: ToTranslate) -> Translation | None:
        return await self._clock.done_after(self._seconds, self._translator.translate(request))


class MeteredAnsweredAfter(AnsweredAfter):
    def __init__(self, seconds: float, translator: MeteredTranslator, clock: SteppedClock) -> None:
        super().__init__(seconds, translator, clock)
        self._metered = translator

    @property
    def used(self) -> HaikuUse:
        return self._metered.used
