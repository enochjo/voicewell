from collections.abc import Iterator, MutableSequence
from dataclasses import replace
from pathlib import Path
from typing import Literal, override

import httpx2
import numpy as np
from searched import met_in, seeds

from voicewell.front_desk.faked import Line
from voicewell.shared.desk_link import EnrolledVoice, VoiceForgotten
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.test_front_desk.evening import ANN, FIRST, Voicewell, on_an_evening

_NAMES, _NAMES_ELSEWHERE = ("Ann", "Anna", "Anne"), ("Annie", "Annika")
_MOST_CHANGES, _RENAMES_ELSEWHERE, _FORGETS, _CARRIES_WELL = 20, 0.2, 0.05, 0.2

type _Fate = Literal["answered", "lost", "held up", "answer lost"]
type _Situation = _Fate | Literal["arrives late", "renamed elsewhere"]

_FATES: tuple[_Fate, ...] = ("answered", "answered", "lost", "held up", "answer lost")


class _BadNetwork(httpx2.AsyncBaseTransport):
    def __init__(self, line: Line, random: np.random.Generator) -> None:
        self._line = line
        self._random = random
        self._held_up: list[httpx2.Request] = []
        self.carries_well = False
        self.met: list[_Situation] = []

    @override
    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        await self.delivers_some_held_up()
        fate = "answered" if self.carries_well else _FATES[self._random.integers(len(_FATES))]
        self.met.append(fate)
        if fate == "held up":
            self._held_up.append(request)
        if fate in {"lost", "held up"}:
            raise httpx2.ReadTimeout("no answer came in time")
        answer = await self._line.handle_async_request(request)
        if fate == "answer lost":
            raise httpx2.ReadTimeout("the answer was lost")
        return answer

    async def delivers_some_held_up(self) -> None:
        for late in [each for each in self._held_up if self._random.random() < 1 / 2]:
            self._held_up.remove(late)
            self.met.append("arrives late")
            await self._line.handle_async_request(late)


@on_an_evening
async def _changes_a_voice_over_a_bad_network(v: Voicewell, seed: int, met: MutableSequence[_Situation]) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(2)
    order, random = v.sessions[0].order, np.random.default_rng(seed)
    network = _BadNetwork(Line(v), random)
    session, elsewhere = FrontDeskOverTheWeb(order, lambda: network), FrontDeskOverTheWeb(order, lambda: Line(v))

    believed: EnrolledVoice | VoiceForgotten | None = None
    unread: EnrolledVoice | None = None
    for _ in range(random.integers(_MOST_CHANGES)):
        if (
            random.random() < _RENAMES_ELSEWHERE
            and (renamed := await _renamed(elsewhere, random.choice(_NAMES_ELSEWHERE))) is not None
        ):
            network.met.append("renamed elsewhere")
            unread = renamed
        asked = _a_change(random)
        network.carries_well = random.random() < _CARRIES_WELL
        while (answer := await _asks(session, asked)) is None:
            asked = asked if isinstance(asked, VoiceForgotten) else _a_change(random)
        assert answer == (unread or asked), network.met
        believed, unread = answer, None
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


async def _renamed(elsewhere: FrontDeskOverTheWeb, name: str) -> EnrolledVoice | None:
    for voice in await elsewhere.voices() or ():
        if voice.name != name:
            renamed = replace(voice, name=name)
            assert await elsewhere.keep_voice(renamed) == renamed
            return renamed
    return None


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
        "lost",
        "held up",
        "answer lost",
        "arrives late",
        "renamed elsewhere",
    }
