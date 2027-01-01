import asyncio
import itertools
from array import array
from collections import defaultdict
from datetime import UTC, datetime

import numpy as np
import pytest
import torch

from voicewell.session.hearing.recordings import (
    Ask,
    LivePhrase,
    PhraseGone,
    Recordings,
    SettledPhrase,
    WhatIsBeingSaid,
    WhatWasSaid,
    WhoTalks,
)
from voicewell.session.ids import AudioKey, PhraseId
from voicewell.session.listener import RATE, RecordingId
from voicewell.session.listener.fake import FakeListener, Said, sound_at
from voicewell.test_session.searched import seeds

_PHONES = ("host", "guest", "third")
_MOST_RECORDINGS_OF_ONE_PHONE = 4
_TICK_SECONDS = 0.25
_TICKS = 60
_FRAMES_MISTAKEN = 0.01
_ANSWERED_BY_NOW = 0.8
_TAPS_TO_RECORD = 0.3
_STOPS_RECORDING = 0.03
_HAS_A_SIGNAL = 0.8


class _PlayedPhone:
    def __init__(self, name: str) -> None:
        self.name = name
        self.numbers = iter(range(1, _MOST_RECORDINGS_OF_ONE_PHONE + 1))
        self.recording: RecordingId | None = None
        self.recorded_from = 0.0


class _NoisyEvening:
    def __init__(self, seed: int) -> None:
        self._random = np.random.default_rng(seed)
        self._script = [self._line(number) for number in range(8)]
        self._listener = FakeListener(self._script)
        for phone in _PHONES:
            self._listener.knows(phone, audio_key=AudioKey(phone))
        self._phones = [_PlayedPhone(name) for name in _PHONES]
        self._asked: list[Ask] = []
        self._now = 0.0
        self.told = defaultdict[PhraseId, list[LivePhrase | SettledPhrase | PhraseGone]](list)
        self.recordings = Recordings(
            self._listener.streaming,
            began=datetime(2026, 1, 1, tzinfo=UTC),
            take=lambda news: self.told[news.id].append(news),
            is_shown=lambda phrase: phrase in self.told and not isinstance(self.told[phrase][-1], PhraseGone),
        )

    def _line(self, number: int) -> Said:
        recordings = [phone if nth == 1 else f"{phone} {nth}" for phone in _PHONES for nth in range(1, 5)]
        return Said(
            str(self._random.choice(["Ann", "Bob"])),
            number * 1.6 + self._random.uniform(0.0, 1.5),
            " ".join(f"word{number}{place}" for place in range(self._random.integers(1, 9))),
            {recording: self._random.uniform(0.01, 0.3) for recording in recordings},
        )

    async def plays(self) -> None:
        for _ in range(_TICKS):
            self._now += _TICK_SECONDS
            for phone in self._phones:
                self._does_something(phone)
            self._asked += self.recordings.to_ask()
            while self._asked and self._random.random() < _ANSWERED_BY_NOW:
                await self._answers_one()
        for phone in self._phones:
            self._leaves(phone)
        self._asked += self.recordings.to_ask()
        while self._asked:
            await self._answers_one()

    def _does_something(self, phone: _PlayedPhone) -> None:
        if phone.recording is None:
            if self._random.random() < _TAPS_TO_RECORD and (number := next(phone.numbers, None)) is not None:
                phone.recording, phone.recorded_from = RecordingId(AudioKey(phone.name), number), self._now
        elif self._random.random() < _STOPS_RECORDING:
            self._leaves(phone)
        elif self._random.random() < _HAS_A_SIGNAL:
            self._hands_in(phone, phone.recording)

    def _leaves(self, phone: _PlayedPhone) -> None:
        if phone.recording is not None:
            self._hands_in(phone, phone.recording)
            self.recordings.leave(phone.recording)
            phone.recording = None

    def _hands_in(self, phone: _PlayedPhone, recording: RecordingId) -> None:
        name = phone.name if recording.number == 1 else f"{phone.name} {recording.number}"
        times = np.arange(round(phone.recorded_from * RATE), round(self._now * RATE)) / RATE
        if len(times):
            samples = array("h", sound_at(self._script, name)(times).tobytes())
            self.recordings.arrived(recording, samples, rate=RATE, at=self._now)
        phone.recorded_from = self._now

    async def _answers_one(self) -> None:
        ask = self._asked.pop(self._random.integers(len(self._asked)))
        match ask:
            case WhoTalks(steps, then):
                then([self._with_mistakes(each) for each in await self._listener.who_talks(steps)], now=self._now)
            case WhatIsBeingSaid(talking, then):
                then(await self._listener.live(talking))
            case WhatWasSaid(clearest_first, then):
                then(await self._listener.settled(clearest_first))
        self._asked += self.recordings.to_ask()

    def _with_mistakes(self, chances: torch.Tensor) -> torch.Tensor:
        mistaken = torch.from_numpy(self._random.random(tuple(chances.shape)) < _FRAMES_MISTAKEN)
        return torch.where(mistaken, 1 - chances, chances)


@pytest.mark.parametrize("seed", seeds(8, nightly=100))
def test_every_phrase_told_of_comes_to_an_end_however_phones_come_and_go_and_the_diarizer_errs(seed: int) -> None:
    evening = _NoisyEvening(seed)

    asyncio.run(evening.plays())

    assert evening.recordings.all_heard
    assert any(isinstance(news, SettledPhrase) for told in evening.told.values() for news in told)
    for told in evening.told.values():
        assert not isinstance(told[-1], LivePhrase), told
        after_settling = list(itertools.dropwhile(lambda news: not isinstance(news, SettledPhrase), told))
        assert len(after_settling) <= 1, told
