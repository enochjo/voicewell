import asyncio
import itertools
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Literal, override

import numpy as np
import pytest

from voicewell.session.listener.fake import Said, sound_at
from voicewell.shared.clock.fake import SettlingLoop
from voicewell.test_session.played_table import HeldPhone
from voicewell.test_session.playing import EVERY_PHONE, a_guest, a_session, the_host, who_said
from voicewell.test_session.searched import seeds

_WORDS = (
    "apple river candle monday window seven garden purple ladder winter pocket silver forest letter bridge cotton "
    "market island pepper saddle thunder violet whistle yellow zebra anchor basket copper dragon engine falcon ginger "
    "harbour jacket kettle lemon magnet needle orange parrot quarter ribbon spider tunnel umbrella velvet walnut"
)
_CUT_WITHIN_SECONDS = 0.3
_TURNS = 5
_SETTLES_WITHIN_SECONDS = 14.0


type _What = Literal["taps to record", "stops recording", "loses its signal", "has a signal again"]


@dataclass(frozen=True)
class _Happens:
    at: float
    phone: str
    what: _What


@dataclass(frozen=True)
class _Evening:
    script: Sequence[Said]
    happens: Sequence[_Happens]

    def speaker_of_each_word_not_cut_short(self) -> dict[str, str]:
        cuts = [each.at for each in self.happens if each.what in {"taps to record", "stops recording"}]
        return {
            word: said.speaker
            for said in self.script
            for word, since, to in _each_word_of(said)
            if not any(since - _CUT_WITHIN_SECONDS <= cut <= to + _CUT_WITHIN_SECONDS for cut in cuts)
        }

    @override
    def __str__(self) -> str:
        said = [(each.at, f'{each.speaker} says "{each.words}"') for each in self.script]
        done = [(each.at, f"{each.phone} {each.what}") for each in self.happens]
        return "\n".join(f"{at:5.1f} {what}" for at, what in sorted([*said, *done]))


def _each_word_of(said: Said) -> Iterator[tuple[str, float, float]]:
    words = said.words.split()
    each = (said.end - said.at) / len(words)
    for number, word in enumerate(words):
        yield word, said.at + number * each, said.at + (number + 1) * each


def _evening(seed: int) -> _Evening:
    random = np.random.default_rng(seed)
    words = iter(random.permutation(_WORDS.split()).tolist())
    script, at = list[Said](), 2.0
    for _ in range(_TURNS):
        line = Said(
            str(random.choice(["Ann", "Bob"])),
            at,
            " ".join(itertools.islice(words, int(random.integers(3, 8)))),
            EVERY_PHONE,
        )
        script.append(line)
        at = line.end + round(random.uniform(0.7, 4.0), 1)
    happens = [each for phone in ("guest", "third") for each in _comings_and_goings(random, phone, until=at)]
    return _Evening(script, sorted(happens, key=lambda each: each.at))


def _comings_and_goings(random: np.random.Generator, phone: str, *, until: float) -> Iterator[_Happens]:
    at = round(random.uniform(0.0, until / 2), 1)
    what: _What = "taps to record"
    while at < until:
        yield _Happens(at, phone, what)
        at = round(at + random.uniform(0.5, until / 2), 1)
        match what:
            case "taps to record" | "has a signal again":
                what = "stops recording" if random.integers(2) else "loses its signal"
            case "loses its signal":
                what = "has a signal again"
            case "stops recording":
                what = "taps to record"


class _Recordings:
    def __init__(self, script: Sequence[Said]) -> None:
        self._script = script
        self._numbers = itertools.count(2)
        self._named: dict[str, int] = {}

    async def does(self, name: str, phone: HeldPhone, what: _What) -> None:
        match what:
            case "taps to record":
                self._named[name] = self._named.get(name, 0) + 1
                number = self._named[name]
                await phone.tap(sound_at(self._script, name if number == 1 else f"{name} {number}"))
            case "stops recording":
                await phone.stop_recording()
            case "loses its signal":
                await phone.lose_signal()
            case "has a signal again":
                await phone.regain_signal()


async def _plays(evening: _Evening) -> HeldPhone:
    async with a_session(evening.script) as session:
        phones = {
            "host": await the_host(session),
            "guest": await a_guest(session),
            "third": await a_guest(session, name="third"),
        }
        recordings = _Recordings(evening.script)
        await recordings.does("host", phones["host"], "taps to record")
        for each in evening.happens:
            await session.play_for(each.at - session.now)
            await recordings.does(each.phone, phones[each.phone], each.what)
        await session.play_for(evening.script[-1].end + _SETTLES_WITHIN_SECONDS - session.now)
        return phones["host"]


@pytest.mark.parametrize("seed", seeds(8, nightly=100))
def test_every_word_shows_once_under_who_said_it_however_phones_come_and_go(seed: int) -> None:
    evening = _evening(seed)

    host = asyncio.run(_plays(evening), loop_factory=SettlingLoop)

    speaker_of = evening.speaker_of_each_word_not_cut_short()
    read = [(voice, word) for voice, words in who_said(host) for word in words.split() if word in speaker_of]
    assert [word for _, word in read] == [*speaker_of], f"\n{evening}"
    assert len({(voice, speaker_of[word]) for voice, word in read}) == len(set(speaker_of.values())), f"\n{evening}"
