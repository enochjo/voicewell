from collections.abc import Iterator, MutableSequence
from dataclasses import replace
from pathlib import Path
from typing import Literal, override

import httpx2
import numpy as np
from searched import met_in, seeds

from voicewell.front_desk.faked import Line
from voicewell.shared.desk_link import EnrolledVoice, SessionOrder, VoiceForgotten
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.test_front_desk.evening import ANN, FIRST, Voicewell, on_an_evening

_NAMES, _NAMES_ELSEWHERE = ("Ann", "Anna", "Anne"), ("Anna", "Anne", "Annie")
_MOST_CHANGES, _CARRIES_WELL = 60, 0.05
_SELDOM, _OFTEN = 0.02, 0.5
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


class _Elsewhere:
    def __init__(self, order: SessionOrder, line: Line, random: np.random.Generator) -> None:
        self._desk = FrontDeskOverTheWeb(order, lambda: line)
        self._random = random
        self._unread: EnrolledVoice | None = None

    async def voices(self) -> tuple[EnrolledVoice, ...] | None:
        return await self._desk.voices()

    async def may_rename(self, chance: float) -> bool:
        name = self._random.choice(_NAMES_ELSEWHERE)
        if self._random.random() >= chance:
            return False
        for voice in await self.voices() or ():
            if voice.name != name:
                given = replace(voice, name=name)
                assert await self._desk.keep_voice(given) == given
                self._unread = given
                return True
        return False

    def takes_unread(self) -> EnrolledVoice | None:
        unread, self._unread = self._unread, None
        return unread


@on_an_evening
async def _changes_a_voice_over_a_bad_network(v: Voicewell, seed: int, met: MutableSequence[_Situation]) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(2)
    order, random = v.sessions[0].order, np.random.default_rng(seed)
    network = _BadNetwork(Line(v), random)
    session, elsewhere = FrontDeskOverTheWeb(order, lambda: network), _Elsewhere(order, Line(v), random)

    chance_of_each = random.choice((_SELDOM, _OFTEN))
    believed: EnrolledVoice | VoiceForgotten | None = None
    for _ in range(random.integers(_MOST_CHANGES)):
        asked: EnrolledVoice | VoiceForgotten | None = None
        answer: EnrolledVoice | VoiceForgotten | None = None
        while answer is None:
            network.carries_well = random.random() < _CARRIES_WELL
            if await elsewhere.may_rename(chance_of_each):
                network.met.append("renamed elsewhere")
            if not isinstance(asked, VoiceForgotten):
                asked = _a_change(random, chance_of_forgetting=chance_of_each)
            answer = await _asks(session, asked)
        assert answer == (elsewhere.takes_unread() or asked), network.met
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


def _a_change(random: np.random.Generator, *, chance_of_forgetting: float) -> EnrolledVoice | VoiceForgotten:
    return VoiceForgotten() if random.random() < chance_of_forgetting else replace(ANN, name=random.choice(_NAMES))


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
