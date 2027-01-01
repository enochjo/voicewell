from collections.abc import Callable, Generator, Iterable, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from voicewell.test_session.played_orders.events import (
    SPOKEN,
    Arrives,
    Chooses,
    CreditsAre,
    EndsIt,
    Event,
    Forgetting,
    FrontDeskEndsIt,
    Goes,
    How,
    IsAnswered,
    IsSaid,
    JudgingOf,
    KeepingOf,
    Leaves,
    Names,
    Question,
    ReadingOf,
    Settles,
    TimePasses,
    TranslationOf,
)
from voicewell.test_session.played_orders.held_asks import (
    KOREAN_FOR,
    MADE_UP,
    NAME_ELSEWHERE,
    NUMBERED,
    Asked,
    phrases_in,
    read_as,
    translated,
)
from voicewell.test_session.played_orders.noisy_evening import NoisyEvening
from voicewell.test_session.played_orders.play import Cast, Moment, Play, PlayedPhone
from voicewell.test_session.played_orders.played_taps import PlayedTaps
from voicewell.test_session.played_orders.shape import shape_of

__all__ = [
    "KOREAN_FOR",
    "MADE_UP",
    "NAME_ELSEWHERE",
    "NUMBERED",
    "SPOKEN",
    "Arrives",
    "Asked",
    "Cast",
    "Chooses",
    "CreditsAre",
    "EndsIt",
    "Event",
    "Forgetting",
    "FrontDeskEndsIt",
    "Goes",
    "How",
    "IsAnswered",
    "IsSaid",
    "JudgingOf",
    "KeepingOf",
    "Leaves",
    "Moment",
    "Names",
    "NoisyEvening",
    "PlayedPhone",
    "PlayedTaps",
    "Question",
    "ReadingOf",
    "Settles",
    "TimePasses",
    "TranslationOf",
    "Tried",
    "Watcher",
    "every_order",
    "phrases_in",
    "random_orders",
    "read_as",
    "translated",
]

_LONGEST = 30
_ENDS_THE_SESSION_SHARE = 0.1


class Watcher(Protocol):
    def sees(self, moment: Moment) -> None: ...

    def sees_all_go_well(self, moment: Moment) -> None: ...


@dataclass(frozen=True)
class Tried:
    orders: int
    events: frozenset[type[Event]]
    answers: frozenset[tuple[type[Question], How]]


class _Order:
    def __init__(self, cast: Cast, watcher: Watcher) -> None:
        self.happened: list[Event] = []
        self.play = Play(cast)
        self._watcher = watcher
        self._now: Moment | None = None

    @property
    def shape(self) -> int:
        return hash(shape_of((self.play, self._watcher)))

    def happens(self, event: Event) -> None:
        self.happened.append(event)
        with self._telling():
            self._now = self.play.happens(event)
            self._watcher.sees(self._now)

    def ends_well(self) -> None:
        for event in self.play.all_goes_well():
            self.happens(event)
        with self._telling():
            assert self._now is not None, "an order has events"
            self._watcher.sees_all_go_well(self._now)

    @contextmanager
    def _telling(self) -> Generator[None]:
        try:
            yield
        except Exception as broken:
            broken.add_note("\n  ".join(["What happened:", *map(str, self.happened)]))
            raise


def every_order(cast: Cast, watched_by: Callable[[], Watcher], *, begins: Sequence[Event], steps: int) -> Tried:
    met, tried = set[int](), list[_Order]()
    reached: Sequence[tuple[Event, ...]] = [tuple(begins)]
    for _ in range(steps):
        further = [
            (*before, event) for before in reached for event in _played(cast, watched_by(), before).play.may_happen()
        ]
        reached = []
        for events in further:
            order = _played(cast, watched_by(), events)
            if (shape := order.shape) not in met:
                met.add(shape)
                reached.append(events)
                order.ends_well()
                tried.append(order)
    return _tried(tried)


def random_orders(
    cast: Cast, watched_by: Callable[[], Watcher], *, begins: Sequence[Event], seeds: Iterable[int]
) -> Tried:
    tried = []
    for seed in seeds:
        random, order = np.random.default_rng(seed), _played(cast, watched_by(), begins)
        for _ in range(random.integers(1, _LONGEST, endpoint=True)):
            seldom = random.random() < _ENDS_THE_SESSION_SHARE
            events = [
                each for each in order.play.may_happen() if seldom or not isinstance(each, EndsIt | FrontDeskEndsIt)
            ]
            order.happens(events[random.integers(len(events))])
        order.ends_well()
        tried.append(order)
    return _tried(tried)


def _played(cast: Cast, watcher: Watcher, events: Sequence[Event]) -> _Order:
    order = _Order(cast, watcher)
    for event in events:
        order.happens(event)
    return order


def _tried(orders: Sequence[_Order]) -> Tried:
    events = {event for order in orders for event in order.happened}
    return Tried(
        len(orders),
        frozenset(type(event) for event in events),
        frozenset((type(event.question), event.how) for event in events if isinstance(event, IsAnswered)),
    )
