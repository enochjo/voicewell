import asyncio
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from datetime import datetime, timedelta
from pathlib import Path

from searched import met_in, seeds

from voicewell.hosting.groups import Group
from voicewell.hosting.page_asks import AllRoomsBusy, Hosting
from voicewell.shared.clock.fake import SettlingLoop
from voicewell.shared.desk_link import HostKey, SessionKey
from voicewell.test_own_machine.played_sessions import (
    Ends,
    HostIsHere,
    Moment,
    PlayedSessions,
    Starts,
    Stops,
    TimePasses,
)

_LEFT_EMPTY = timedelta(minutes=5)
_ANOTHER_IS_LIKELY_WITHIN = timedelta(minutes=30)


class _WhatTheHostIsPromised:
    def __init__(self, began: datetime) -> None:
        self._on: tuple[Group, Hosting, datetime] | None = None
        self._spent = set[HostKey]()
        self._used_at = began

    @property
    def keys_let_in(self) -> AbstractSet[SessionKey]:
        return frozenset() if self._on is None else {self._on[1].host_key, self._on[1].guest_key}

    def another_is_likely_soon(self, now: datetime) -> bool:
        return self._on is not None or now < self._used_at + _ANOTHER_IS_LIKELY_WITHIN

    def sees(self, moment: Moment) -> None:
        if self._on is not None:
            left_empty = self._on[2] + _LEFT_EMPTY
            self._is_over(left_empty, if_it_is=moment.now >= left_empty)
        match moment.happened:
            case Starts():
                self._starts(moment.happened, moment.now)
            case Ends(key):
                self._spent.add(key)
                self._is_over(moment.now, if_it_is=key in self.keys_let_in)
            case Stops():
                self._is_over(moment.now, if_it_is=self._on is not None)
            case HostIsHere():
                self._used_at = moment.now
            case TimePasses():
                pass

    def _starts(self, asked: Starts, now: datetime) -> None:
        is_repeated = asked.key in self._spent and asked.key not in self.keys_let_in
        if self._on is None or is_repeated:
            assert isinstance(asked.answer, Hosting)
            assert asked.answer.host_key == asked.key
            if not is_repeated:
                self._on = asked.group, asked.answer, now
                self._spent.add(asked.key)
        elif asked.group == self._on[0]:
            assert asked.answer == self._on[1]
        else:
            assert isinstance(asked.answer, AllRoomsBusy)

    def _is_over(self, at: datetime, *, if_it_is: bool) -> None:
        if if_it_is:
            self._on, self._used_at = None, at


def test_one_session_is_on_at_a_time_from_its_start_until_it_is_ended_or_left_empty(tmp_path: Path) -> None:
    def keeps_its_promises(seed: int) -> set[type[object]]:
        kept_in = tmp_path / str(seed)
        kept_in.mkdir()
        moments = asyncio.run(_played(seed, kept_in), loop_factory=SettlingLoop)
        _keeps_what_the_host_is_promised(moments)
        starts = [each.happened for each in moments if isinstance(each.happened, Starts)]
        return {type(each.happened) for each in moments} | {type(start.answer) for start in starts}

    assert met_in(seeds(80, nightly=1000), keeps_its_promises) == {
        Starts,
        Ends,
        HostIsHere,
        TimePasses,
        Stops,
        Hosting,
        AllRoomsBusy,
    }


async def _played(seed: int, kept_in: Path) -> list[Moment]:
    return [moment async for moment in PlayedSessions(seed, kept_in=kept_in).moments()]


def _keeps_what_the_host_is_promised(moments: Sequence[Moment]) -> None:
    promised = _WhatTheHostIsPromised(moments[0].now)
    for number, moment in enumerate(moments, start=1):
        promised.sees(moment)
        so_far = "\n".join(str(each.happened) for each in moments[:number])
        assert moment.keys_let_in == promised.keys_let_in, so_far
        assert moment.another_is_likely_soon == promised.another_is_likely_soon(moment.now), so_far
