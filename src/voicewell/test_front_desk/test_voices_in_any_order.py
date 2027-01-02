from collections.abc import Iterator, MutableSequence, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Literal, override

import httpx2
import numpy as np
from searched import met_in, seeds

from voicewell.front_desk.faked import Line
from voicewell.shared.desk_link import EnrolledVoice, FromSession, KeepVoice, SessionOrder, VoiceForgotten
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.wire import read_any_version
from voicewell.test_front_desk.evening import ANN, FIRST, Voicewell, on_an_evening

_NAMES, _NAMES_ELSEWHERE = ("Ann", "Anna", "Anne"), ("Anna", "Anne", "Annie")
_MOST_CHANGES, _RENAMES_ELSEWHERE, _FORGETS, _CARRIES_WELL = 60, 0.05, 0.01, 0.05
_MORE_THAN_ANY_ORDER_NEEDS = 1000

type _Fate = Literal["answered", "held up", "answer lost"]
type _Situation = _Fate | Literal["arrives late", "renamed elsewhere"]

_FATES: tuple[_Fate, ...] = ("answered", "answered", "held up", "answer lost")


class _BadNetwork(httpx2.AsyncBaseTransport):
    def __init__(self, line: Line, random: np.random.Generator) -> None:
        self._line = line
        self._random = random
        self._held_up: list[httpx2.Request] = []
        self.carries_well = False
        self.met: list[_Situation] = []

    @override
    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        assert len(self.met) < _MORE_THAN_ANY_ORDER_NEEDS, "the session asks forever"
        await self.delivers_some_held_up()
        fate = "answered" if self.carries_well else _FATES[self._random.integers(len(_FATES))]
        self.met.append(fate)
        if fate == "held up":
            self._held_up.append(request)
            raise httpx2.ReadTimeout("no answer came in time")
        answer = await self._line.handle_async_request(request)
        await self.delivers_some_held_up()
        if fate == "answer lost":
            raise httpx2.ReadTimeout("the answer was lost")
        return answer

    async def delivers_some_held_up(self) -> None:
        for late in [each for each in self._held_up if self._random.random() < 1 / 2]:
            self._held_up.remove(late)
            self.met.append("arrives late")
            await self._line.handle_async_request(late)


class _NotesWhatIsKept(httpx2.AsyncBaseTransport):
    def __init__(self, carried_by: httpx2.AsyncBaseTransport) -> None:
        self._carried_by = carried_by
        self.asked: list[KeepVoice] = []

    @override
    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        said = read_any_version(request.content.decode(), FromSession)
        if isinstance(said, KeepVoice):
            self.asked.append(said)
        return await self._carried_by.handle_async_request(request)


class _Elsewhere:
    def __init__(self, order: SessionOrder, line: Line, random: np.random.Generator) -> None:
        self._notes = _NotesWhatIsKept(line)
        self._desk = FrontDeskOverTheWeb(order, lambda: self._notes)
        self._random = random
        self._unread: KeepVoice | None = None

    async def voices(self) -> tuple[EnrolledVoice, ...] | None:
        return await self._desk.voices()

    async def may_rename(self) -> bool:
        name = self._random.choice(_NAMES_ELSEWHERE)
        if self._random.random() >= _RENAMES_ELSEWHERE:
            return False
        for voice in await self.voices() or ():
            if voice.name != name:
                given = replace(voice, name=name)
                assert await self._desk.keep_voice(given) == given
                self._unread = self._notes.asked[-1]
                return True
        return False

    def takes_unread(self, *, asked_by_the_session: Sequence[KeepVoice]) -> EnrolledVoice | None:
        unread, self._unread = self._unread, None
        return None if unread is None or unread in asked_by_the_session else unread.voice


@on_an_evening
async def _changes_a_voice_over_a_bad_network(v: Voicewell, seed: int, met: MutableSequence[_Situation]) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(2)
    order, random = v.sessions[0].order, np.random.default_rng(seed)
    network = _BadNetwork(Line(v), random)
    notes = _NotesWhatIsKept(network)
    session, elsewhere = FrontDeskOverTheWeb(order, lambda: notes), _Elsewhere(order, Line(v), random)

    believed: EnrolledVoice | VoiceForgotten | None = None
    for _ in range(random.integers(_MOST_CHANGES)):
        asked: EnrolledVoice | VoiceForgotten | None = None
        answer: EnrolledVoice | VoiceForgotten | None = None
        while answer is None:
            network.carries_well = random.random() < _CARRIES_WELL
            if believed is not None and await elsewhere.may_rename():
                network.met.append("renamed elsewhere")
            if not isinstance(asked, VoiceForgotten):
                asked = _a_change(random)
            answer = await _asks(session, asked)
        assert answer == (elsewhere.takes_unread(asked_by_the_session=notes.asked) or asked), network.met
        believed = answer
        if isinstance(believed, VoiceForgotten):
            break
    for _ in range(3):
        await network.delivers_some_held_up()

    stands = await elsewhere.voices()
    assert stands == ((believed,) if isinstance(believed, EnrolledVoice) else ()), network.met
    met.extend(network.met)


async def _asks(
    session: FrontDeskOverTheWeb, asked: EnrolledVoice | VoiceForgotten
) -> EnrolledVoice | VoiceForgotten | None:
    if isinstance(asked, VoiceForgotten):
        return await session.forget_voice(ANN.id)
    return await session.keep_voice(asked)


def _a_change(random: np.random.Generator) -> EnrolledVoice | VoiceForgotten:
    return VoiceForgotten() if random.random() < _FORGETS else replace(ANN, name=random.choice(_NAMES))


def test_what_a_session_was_last_told_of_a_voice_stands_whatever_is_lost_or_comes_late(tmp_path: Path) -> None:
    def plays(seed: int) -> Iterator[_Situation]:
        kept_in, met = tmp_path / str(seed), list[_Situation]()
        kept_in.mkdir()
        _changes_a_voice_over_a_bad_network(Voicewell(kept_in), seed, met)
        yield from met

    assert met_in(seeds(150, nightly=1000), plays) == {
        "answered",
        "held up",
        "answer lost",
        "arrives late",
        "renamed elsewhere",
    }
