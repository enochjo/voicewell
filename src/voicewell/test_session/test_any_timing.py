import asyncio
import itertools
import math
import string
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Literal, override

import numpy as np
from searched import played_with, seeds

from voicewell.session.listener.fake import Said, nth_recording, sound_at
from voicewell.shared.clock.fake import SettlingLoop
from voicewell.test_session.played_table import HeldPhone
from voicewell.test_session.playing import EVERY_PHONE, a_guest, a_session, all_words, the_host, who_said

_WORDS = (
    "apple river candle monday window seven garden purple ladder winter pocket silver forest letter bridge cotton "
    "market island pepper saddle thunder violet whistle yellow zebra anchor basket copper dragon engine falcon ginger "
    "harbour jacket kettle lemon magnet needle orange parrot quarter ribbon spider tunnel umbrella velvet walnut"
)
_MANY_WORDS = tuple(f"{one}{other}" for one in ("river", "candle", "garden") for other in string.ascii_lowercase)
_CUT_WITHIN_SECONDS = 0.3
_WHO_MAY_RECORD = ("host", "guest", "third")
_TURNS = 5
_LONG_TURNS = 4
_SETTLES_WITHIN_SECONDS = 14.0
_LONG_SECONDS = 8.0
_AT_ONCE_SECONDS = 1.0


type _What = Literal["taps to record", "stops recording", "loses its signal", "has a signal again"]

type _Situation = Literal[
    "one Phone alone hears a line",
    "several Phones hear a whole line",
    "a Phone starts to record during a line",
    "a Phone loses its signal during a line",
    "someone else replies at once",
    "someone talks for long",
]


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
        recorded = [each for phone in _WHO_MAY_RECORD for each in self._recorded_by(phone)]
        return {
            word: said.speaker
            for said in self.script
            for word, since, to in _each_word_of(said)
            if any(first < since and to < last for first, last in recorded)
            and not any(
                since - _CUT_WITHIN_SECONDS <= cut <= to + _CUT_WITHIN_SECONDS for each in recorded for cut in each
            )
        }

    def situations(self) -> Iterator[_Situation]:
        for before, line in itertools.pairwise([None, *self.script]):
            assert line is not None, "only the first has no line before it"
            during = {each.what for each in self.happens if line.at < each.at < line.end}
            match sum(self._is_heard_whole(line, phone) for phone in _WHO_MAY_RECORD):
                case 0:
                    pass
                case 1:
                    yield "one Phone alone hears a line"
                case _:
                    yield "several Phones hear a whole line"
            if "taps to record" in during:
                yield "a Phone starts to record during a line"
            if "loses its signal" in during:
                yield "a Phone loses its signal during a line"
            if before is not None and before.speaker != line.speaker and line.at - before.end < _AT_ONCE_SECONDS:
                yield "someone else replies at once"
            if line.end - line.at > _LONG_SECONDS:
                yield "someone talks for long"

    def _is_heard_whole(self, line: Said, phone: str) -> bool:
        return any(first < line.at and line.end < last for first, last in self._recorded_by(phone))

    def _recorded_by(self, phone: str) -> Iterator[tuple[float, float]]:
        taps = [
            each.at
            for each in self.happens
            if each.phone == phone and each.what in {"taps to record", "stops recording"}
        ]
        return itertools.zip_longest(taps[::2], taps[1::2], fillvalue=math.inf)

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
    return _Evening(script, [_Happens(0.0, "host", "taps to record"), *sorted(happens, key=lambda each: each.at)])


def _evening_of_long_talk(seed: int) -> _Evening:
    random = np.random.default_rng(seed)
    words = iter(random.permutation(_MANY_WORDS).tolist())
    recordings = [nth_recording(phone, number) for phone in _WHO_MAY_RECORD for number in range(1, 20)]
    script, at = list[Said](), 2.0
    for _ in range(_LONG_TURNS):
        line = Said(
            str(random.choice(["Ann", "Bob"])),
            at,
            " ".join(itertools.islice(words, int(random.integers(3, 20)))),
            {recording: random.uniform(0.04, 0.3) for recording in recordings},
            parts_words=True,
        )
        script.append(line)
        at = line.end + random.uniform(0.2, 3.5)
    happens = [each for phone in _WHO_MAY_RECORD for each in _comings_and_goings(random, phone, until=at)]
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
    if what == "has a signal again":
        yield _Happens(until, phone, what)


class _Recordings:
    def __init__(self, script: Sequence[Said]) -> None:
        self._script = script
        self._numbers = itertools.count(2)
        self._named: dict[str, int] = {}

    async def does(self, name: str, phone: HeldPhone, what: _What) -> None:
        match what:
            case "taps to record":
                self._named[name] = self._named.get(name, 0) + 1
                await phone.tap(sound_at(self._script, nth_recording(name, self._named[name])))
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
        for each in evening.happens:
            await session.play_for(each.at - session.now)
            await recordings.does(each.phone, phones[each.phone], each.what)
        await session.play_for(evening.script[-1].end + _SETTLES_WITHIN_SECONDS - session.now)
        return phones["host"]


def test_every_word_shows_once_under_who_said_it_however_phones_come_and_go() -> None:
    met = set[_Situation]()

    for seed in seeds(8, nightly=100):
        evening = _evening(seed)
        met.update(evening.situations())
        with played_with(seed):
            _shows_each_word_once_under_its_speaker(evening)

    assert met == {
        "one Phone alone hears a line",
        "several Phones hear a whole line",
        "a Phone starts to record during a line",
        "a Phone loses its signal during a line",
        "someone else replies at once",
    }


def _shows_each_word_once_under_its_speaker(evening: _Evening) -> None:
    host = asyncio.run(_plays(evening), loop_factory=SettlingLoop)
    speaker_of = evening.speaker_of_each_word_not_cut_short()
    read = [(voice, word) for voice, words in who_said(host) for word in words.split() if word in speaker_of]
    assert [word for _, word in read] == [*speaker_of], f"\n{evening}"
    assert len({(voice, speaker_of[word]) for voice, word in read}) == len(set(speaker_of.values())), f"\n{evening}"


def test_no_word_is_lost_or_doubled_between_phones_through_long_talk() -> None:
    met = set[_Situation]()

    for seed in seeds(4, nightly=50):
        evening = _evening_of_long_talk(seed)
        met.update(evening.situations())
        with played_with(seed):
            host = asyncio.run(_plays(evening), loop_factory=SettlingLoop)
            words = evening.speaker_of_each_word_not_cut_short()
            assert sorted(word for word in all_words(host).split() if word in words) == sorted(words), f"\n{evening}"

    assert met == {
        "one Phone alone hears a line",
        "several Phones hear a whole line",
        "a Phone starts to record during a line",
        "a Phone loses its signal during a line",
        "someone else replies at once",
        "someone talks for long",
    }
