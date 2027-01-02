import asyncio
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx2
import numpy as np
import pytest
from searched import seeds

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
_ORDER = SessionOrder(
    SessionSecret("secret"),
    "https://front-desk.test",
    HostKey("host"),
    GuestKey("guest"),
    datetime(2027, 1, 1, tzinfo=ZoneInfo("UTC")),
    "",
)


class _BadNetwork:
    def __init__(self, random: np.random.Generator) -> None:
        self._random = random
        self._held_up: list[VoiceChange] = []
        self.stands: KeptVoice | VoiceForgotten | None = None
        self.what_happened: list[str] = []

    def carries(self, request: httpx2.Request) -> httpx2.Response:
        asked = read_any_version(request.content.decode(), FromSession)
        assert isinstance(asked, KeepVoice | ForgetVoice)
        self.delivers_some_held_up()
        fate = self._random.choice(["answered", "answered", "lost", "held up", "answer lost"])
        self.what_happened.append(f"{fate}: {asked}")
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
            self.what_happened.append(f"arrives late: {late}")
            self.stands = what_stands(self.stands, late)


async def _changes_a_voice(random: np.random.Generator, network: _BadNetwork) -> EnrolledVoice | VoiceForgotten:
    desk = FrontDeskOverTheWeb(_ORDER, lambda: httpx2.MockTransport(network.carries))
    believed: EnrolledVoice | VoiceForgotten = _ANN
    for _ in range(4):
        answer = None
        while answer is None:
            name = random.choice([*_NAMES, "forgotten"], p=[0.3, 0.3, 0.3, 0.1])
            if name == "forgotten":
                answer = await desk.forget_voice(_ANN.id)
            else:
                answer = await desk.keep_voice(replace(_ANN, name=str(name)))
        believed = answer
        if isinstance(believed, VoiceForgotten):
            break
    return believed


@pytest.mark.parametrize("seed", seeds(300, nightly=5000))
def test_what_a_session_was_last_told_of_a_voice_stands_whatever_is_lost_or_comes_late(seed: int) -> None:
    random = np.random.default_rng(seed)
    network = _BadNetwork(random)

    believed = asyncio.run(_changes_a_voice(random, network))
    for _ in range(3):
        network.delivers_some_held_up()

    stands = network.stands.voice if isinstance(network.stands, KeptVoice) else network.stands
    assert stands == believed, "\n".join(network.what_happened)
