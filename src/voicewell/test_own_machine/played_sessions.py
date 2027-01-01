from base64 import b64encode
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal, assert_never

import numpy as np

from voicewell.hosting.database import Database
from voicewell.hosting.groups import AccountId, Group, Groups
from voicewell.hosting.page_asks import KEY_BYTES, AllRoomsBusy, Hosting, Ready, YourSession
from voicewell.own_machine.sessions import Hears, OneAtATime
from voicewell.session.listener.fake import FakeListener
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.desk_link import HostKey, SessionKey

_STEPS = 40
_KEYS = tuple(HostKey(b64encode(letter * KEY_BYTES).decode()) for letter in (b"A", b"B", b"C", b"D", b"E", b"F"))
_MINUTES_THAT_PASS = (0, 1, 4, 20)

type _Choice = Literal["starts", "ends", "time passes", "host is here"]

_CHOICES: tuple[_Choice, ...] = ("starts", "starts", "ends", "time passes", "host is here")


@dataclass(frozen=True)
class Starts:
    group: Group
    key: HostKey
    answer: YourSession | AllRoomsBusy


@dataclass(frozen=True)
class Ends:
    key: HostKey


@dataclass(frozen=True)
class HostIsHere:
    pass


@dataclass(frozen=True)
class TimePasses:
    minutes: int


@dataclass(frozen=True)
class Stops:
    pass


type _Event = Starts | Ends | HostIsHere | TimePasses | Stops


@dataclass(frozen=True)
class Moment:
    happened: _Event
    now: datetime
    keys_let_in: frozenset[SessionKey]
    another_is_likely_soon: bool


class PlayedSessions:
    def __init__(self, seed: int, *, kept_in: Path) -> None:
        self._random = np.random.default_rng(seed)
        self._clock = SteppedClock()
        groups = Groups(Database(kept_in / "voicewell.db"))
        self._groups = [groups.make(AccountId(1), name) for name in ("Family", "Choir")]
        hears = Hears(FakeListener([]), FakeWriter(self._clock, 0.3), self._clock)
        self._sessions = OneAtATime(groups, hears)
        self._keys = set[SessionKey](_KEYS)

    async def moments(self) -> AsyncIterator[Moment]:
        yield self._moment(TimePasses(0))
        for _ in range(_STEPS):
            yield self._moment(await self._something_happens())
        await self._sessions.stop()
        yield self._moment(Stops())

    async def _something_happens(self) -> _Event:
        key = _KEYS[self._random.integers(len(_KEYS))]
        match choice := _CHOICES[self._random.integers(len(_CHOICES))]:
            case "starts":
                return self._starts(self._groups[self._random.integers(len(self._groups))], key)
            case "ends":
                await self._sessions.end(key)
                return Ends(key)
            case "time passes":
                minutes = int(self._random.choice(_MINUTES_THAT_PASS))
                await self._clock.run_on(minutes * 60)
                return TimePasses(minutes)
            case "host is here":
                self._sessions.host_is_here()
                return HostIsHere()
            case _:
                assert_never(choice)

    def _starts(self, group: Group, key: HostKey) -> Starts:
        answer = self._sessions.start(group, key)
        if isinstance(answer, Hosting):
            self._keys.add(answer.guest_key)
        return Starts(group, key, answer)

    def _moment(self, happened: _Event) -> Moment:
        let_in = {key for key in self._keys if isinstance(self._sessions.progress(key, address=""), Ready)}
        return Moment(happened, self._clock.now(), frozenset(let_in), self._sessions.are_likely_soon)
