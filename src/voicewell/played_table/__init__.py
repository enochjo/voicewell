"""The Played table: a whole session and its Phones, played by code in memory, on a clock that moves only as asked, for a
session's tests and the Benchmark. Everything enters as in a real session: through `Session`, on each Phone's connections."""

import asyncio
import contextlib
import dataclasses
from collections.abc import AsyncIterator, Coroutine, Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, cast

from starlette.applications import Starlette

from voicewell.played_table.phone import Mic, NotLetIn, Phone, Received, SimulatedPhone
from voicewell.session import HowPlayed, Outside, Session
from voicewell.session.bubbles import BubbleEvent
from voicewell.session.bubbles.translator import MeteredTranslator, ToTranslate, Translation
from voicewell.session.hearing import Listener
from voicewell.session.transcript import Line, RememberedDecoding, TranscriptChange, TranscriptEvent
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.desk_link import FrontDesk, HaikuUse, SessionOrder
from voicewell.shared.desk_link.fake import FakeFrontDesk

__all__ = [
    "Happened",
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
    "table",
]

_USUAL_PHONE = SimulatedPhone()

# All a session tells whoever watches it.
type SessionEvent = TranscriptChange | TranscriptEvent | BubbleEvent


@dataclass(frozen=True)
class Happened:
    """What a session told whoever watches it, `event`, and `at`, in seconds on its clock from its start."""

    at: float
    event: SessionEvent


@dataclass(frozen=True)
class Played:
    """A session as played: all it told whoever watches, in order, and all each Phone was told, by its name."""

    happened: tuple[Happened, ...]
    received: Mapping[str, tuple[Received, ...]]

    @property
    def saved(self) -> tuple[Line, ...]:
        """Every Saved line, in the order saved, each in the voice it was in at the end."""
        lines: dict[int, Line] = {}
        for change in (each.event for each in self.happened if isinstance(each.event, TranscriptChange)):
            for moved in change.moved:
                for id in moved.lines:
                    if id in lines:
                        lines[id] = dataclasses.replace(lines[id], voice=moved.voice)
            lines |= {line.id: line for line in change.lines if line.saved}
        return tuple(lines.values())


class Watching:
    """Whoever watches a session on `clock`, from now, keeping all it is told in `happened`."""

    keeps = True

    def __init__(self, clock: SteppedClock) -> None:
        self._clock = clock
        self._started = clock.now()
        self.happened: list[Happened] = []

    def now(self) -> float:
        """Now, in seconds from when this was made."""
        return (self._clock.now() - self._started).total_seconds()

    def saw(self, event: object) -> None:
        self.happened.append(Happened(self.now(), cast(SessionEvent, event)))


class Table:
    """A session being played, made by `table`. Nothing happens in it but while one of these, or a Phone's, is awaited."""

    def __init__(
        self,
        outside: Outside,
        how: HowPlayed,
        clock: SteppedClock,
        start: "_Starting",
    ) -> None:
        # What the session was started with, its Host key and Guests' key among it.
        self.order = an_order(clock)
        self._clock = clock
        self._start = start
        self._watching = Watching(clock)
        self._phones: dict[str, Phone] = {}
        self._session = Session(outside, self.order, how, self._watching)
        self._web = Starlette(routes=self._session.routes)
        self._running = start(self._session.run())

    @property
    def now(self) -> float:
        """Now, in seconds on the session's clock from its start."""
        return self._watching.now()

    @property
    def over(self) -> bool:
        """Whether the session has ended and its program would exit."""
        return self._running.done()

    @property
    def played(self) -> Played:
        """The session so far."""
        received = {name: tuple(phone.received) for name, phone in self._phones.items()}
        return Played(tuple(self._watching.happened), received)

    async def arrive(self, name: str, key: str, simulated: SimulatedPhone = _USUAL_PHONE) -> Phone:
        """The Phone named `name`, let in with `key`, one of the order's two. Raises NotLetIn if the session doesn't."""
        assert name not in self._phones, f"a Phone named {name} has arrived already"
        phone = Phone(name, simulated, self._web, self._clock, self._watching.now, self._start)
        await phone.arrive(key)
        self._phones[name] = phone
        return phone

    async def play_for(self, seconds: float) -> None:
        """Plays the session on for `seconds`."""
        await self._clock.run_on(seconds)

    async def caught_up(self) -> None:
        """Plays the session on until all recorded is heard, translated and shown, once every Recording so far has ended."""
        await self._clock.run_until(self._session.caught_up())

    async def ended(self) -> None:
        """Plays the session on until it has ended, whatever ends it, and all it still had to do is done or given up."""
        await self._clock.run_until(asyncio.shield(self._running))


@contextlib.asynccontextmanager
async def table(
    listener: Listener,
    translator: MeteredTranslator,
    how: HowPlayed,
    *,
    answers_after: float = 0.0,
    front_desk: FrontDesk | None = None,
    decoding: RememberedDecoding | None = None,
) -> AsyncIterator[Table]:
    """A session just started, until the block ends, each of `translator`'s answers taking `answers_after` seconds of its clock.
    With no `front_desk`, one always answers, for a Group that remembers nobody."""
    clock = SteppedClock.settling()
    outside = Outside(
        listener, _AnsweredAfter(answers_after, translator, clock), front_desk or FakeFrontDesk(), clock, decoding
    )
    try:
        async with asyncio.TaskGroup() as group:
            start = _Starting(group)
            try:
                yield Table(outside, how, clock, start)
            finally:
                start.cancel_all()
    except BaseExceptionGroup as failed:
        # The first failure, in the block or in anything the table runs, as itself.
        raise failed.exceptions[0] from None


def an_order(clock: SteppedClock) -> SessionOrder:
    """What a played session is started with, to end as long from now as a real one."""
    end_by = clock.now() + timedelta(minutes=115)
    return SessionOrder("session-secret", "https://front-desk.played", "host-key", "guest-key", end_by, "", "")


class _Starting:
    # Starts each task of a table, in its one group, and cancels all still running as it ends.

    def __init__(self, group: asyncio.TaskGroup) -> None:
        self._group = group
        self._tasks: list[asyncio.Task[None]] = []

    def __call__(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        task = self._group.create_task(work)
        self._tasks.append(task)
        return task

    def cancel_all(self) -> None:
        for task in self._tasks:
            task.cancel()


class _AnsweredAfter:
    """`translator`, each answer arriving `seconds` after it was asked for on `clock`, however long it took, so that a session
    plays the same each time its answers are the same."""

    def __init__(self, seconds: float, translator: MeteredTranslator, clock: SteppedClock) -> None:
        self._seconds = seconds
        self._translator = translator
        self._clock = clock

    @property
    def used(self) -> HaikuUse:
        return self._translator.used

    async def translate(self, request: ToTranslate) -> Translation | None:
        # The session plays on meanwhile, but never past when the answer arrives until it has.
        return await self._clock.done_after(self._seconds, self._translator.translate(request))
