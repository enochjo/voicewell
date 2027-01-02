import asyncio
from dataclasses import replace
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

import httpx2
import numpy as np
from searched import played_with, seeds

from voicewell.shared.desk_link import (
    EnrolledVoice,
    ForgetVoice,
    FromSession,
    GuestKey,
    HostKey,
    KeepVoice,
    KeptVoice,
    SessionOrder,
    SessionSecret,
    VoiceChange,
    VoiceForgotten,
    VoiceId,
    what_stands,
)
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.wire import read_any_version, written

_ANN = EnrolledVoice(VoiceId("ann"), "Ann", (0.5, 0.25))
_NAMES = ("Ann", "Anna", "Anne")
_GOES_ON, _FORGETS = 0.8, 0.1
_ORDER = SessionOrder(
    SessionSecret("secret"),
    "https://front-desk.test",
    HostKey("host"),
    GuestKey("guest"),
    datetime(2027, 1, 1, tzinfo=ZoneInfo("UTC")),
    "",
)


type _Fate = Literal["answered", "lost", "held up", "answer lost"]
type _Situation = _Fate | Literal["arrives late", "renamed elsewhere"]

_FATES: tuple[_Fate, ...] = ("answered", "answered", "lost", "held up", "answer lost")


class _BadNetwork:
    def __init__(self, random: np.random.Generator) -> None:
        self._random = random
        self._held_up: list[VoiceChange] = []
        self.stands: KeptVoice | VoiceForgotten | None = None
        self.met: list[_Situation] = []

    def carries(self, request: httpx2.Request) -> httpx2.Response:
        asked = read_any_version(request.content.decode(), FromSession)
        assert isinstance(asked, KeepVoice | ForgetVoice)
        self.delivers_some_held_up()
        fate = _FATES[self._random.integers(len(_FATES))]
        self.met.append(fate)
        if fate == "held up":
            self._held_up.append(asked)
        if fate in {"answered", "answer lost"}:
            self.stands = what_stands(self.stands, asked)
        if fate != "answered":
            raise httpx2.ConnectError("no answer")
        assert self.stands is not None
        return httpx2.Response(200, text=written(self.stands))

    def delivers_some_held_up(self) -> None:
        for late in [each for each in self._held_up if self._random.random() < 1 / 2]:
            self._held_up.remove(late)
            self.met.append("arrives late")
            self.stands = what_stands(self.stands, late)

    def renamed_elsewhere(self, name: str) -> EnrolledVoice | None:
        if not isinstance(self.stands, KeptVoice) or self.stands.voice.name == name:
            return None
        self.met.append("renamed elsewhere")
        renamed = replace(self.stands.voice, name=name)
        self.stands = what_stands(self.stands, KeepVoice(renamed, self.stands.version))
        return renamed


async def _changes_a_voice(random: np.random.Generator, network: _BadNetwork) -> EnrolledVoice | VoiceForgotten:
    desk = FrontDeskOverTheWeb(_ORDER, lambda: httpx2.MockTransport(network.carries))
    believed: EnrolledVoice | VoiceForgotten | None = None
    while believed is None or (random.random() < _GOES_ON and not isinstance(believed, VoiceForgotten)):
        renamed = network.renamed_elsewhere(_a_name(random)) if random.integers(2) else None
        forgets = random.random() < _FORGETS
        answer = await _asks(desk, random, forgets=forgets)
        if answer is not None and renamed is not None:
            assert answer == renamed, "a rename made elsewhere stands until the session has read it"
        while answer is None:
            forgets = forgets or random.random() < _FORGETS
            answer = await _asks(desk, random, forgets=forgets)
        believed = answer
    return believed


async def _asks(
    desk: FrontDeskOverTheWeb, random: np.random.Generator, *, forgets: bool
) -> EnrolledVoice | VoiceForgotten | None:
    if forgets:
        return await desk.forget_voice(_ANN.id)
    return await desk.keep_voice(replace(_ANN, name=_a_name(random)))


def _a_name(random: np.random.Generator) -> str:
    return _NAMES[random.integers(len(_NAMES))]


def test_what_a_session_was_last_told_of_a_voice_stands_whatever_is_lost_or_comes_late() -> None:
    met = set[_Situation]()

    for seed in seeds(400, nightly=5000):
        random = np.random.default_rng(seed)
        network = _BadNetwork(random)
        with played_with(seed):
            believed = asyncio.run(_changes_a_voice(random, network))
            for _ in range(3):
                network.delivers_some_held_up()
            stands = network.stands.voice if isinstance(network.stands, KeptVoice) else network.stands
            assert stands == believed, network.met
        met.update(network.met)

    assert met == {"answered", "lost", "held up", "answer lost", "arrives late", "renamed elsewhere"}
