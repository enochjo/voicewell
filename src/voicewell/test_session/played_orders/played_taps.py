from array import array
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from voicewell.session.ids import AudioKey
from voicewell.session.messages import TappedToRecord
from voicewell.session.taps import TappedRecording, Taps

_TAPPED_ON = ("host", "guest", "third")
_TAPS_AND_SOUNDS = 40
_RATE = 8_000
_SAMPLES_A_TICK = 80
_TICKS_A_SECOND = 100
_MOST_TICKS_A_STEP = 5
_LETS_IN_SHARE = 0.1
_TAPS_SHARE = 0.4


@dataclass(frozen=True)
class Tap:
    phone: str
    was_let_in: bool
    number: int | None


@dataclass(frozen=True)
class SoundCame:
    samples: range
    before_the_next_tap: int | None
    kept: Sequence[int]
    is_whole: bool


class _Recorded:
    def __init__(self, recording: TappedRecording, *, phone: str, from_tick: int) -> None:
        self._recording = recording
        self._phone = phone
        self._from_tick = from_tick
        self._until_tick: int | None = None
        self._sent = 0

    def is_tapped(self, phone: str, tick: int) -> None:
        if phone == self._phone and self._until_tick is None:
            self._until_tick = tick

    def sends(self, more: int) -> SoundCame:
        samples = range(self._sent, self._sent + more)
        self._sent = samples.stop
        kept = self._recording.takes(array("l", samples)).tolist()
        before = None if self._until_tick is None else (self._until_tick - self._from_tick) * _SAMPLES_A_TICK
        return SoundCame(samples, before, kept, self._recording.is_whole)


class PlayedTaps:
    def __init__(self, seed: int) -> None:
        self._random = np.random.default_rng(seed)
        self._taps = Taps()
        self._tick = 0
        self._let_in = set[str]()
        self._recorded: list[_Recorded] = []
        self.tapped: list[Tap] = []
        self.sound: list[SoundCame] = []

    def plays(self) -> None:
        for _ in range(_TAPS_AND_SOUNDS):
            self._tick += int(self._random.integers(1, _MOST_TICKS_A_STEP))
            phone, chance = str(self._random.choice(_TAPPED_ON)), self._random.random()
            if chance < _LETS_IN_SHARE and phone not in self._let_in:
                self._is_let_in(phone)
            elif chance < _TAPS_SHARE or not self._recorded:
                self._is_tapped(phone)
            else:
                each = self._recorded[self._random.integers(len(self._recorded))]
                self.sound.append(each.sends(int(self._random.integers(_MOST_TICKS_A_STEP * _SAMPLES_A_TICK))))
        self._is_let_in("latecomer")
        for phone in (*_TAPPED_ON, "latecomer", "latecomer"):
            self._is_tapped(phone)
        self.sound += [each.sends(_TAPS_AND_SOUNDS * _MOST_TICKS_A_STEP * _SAMPLES_A_TICK) for each in self._recorded]

    def _is_let_in(self, phone: str) -> None:
        self._taps.let_in(AudioKey(phone))
        self._let_in.add(phone)

    def _is_tapped(self, phone: str) -> None:
        recording = self._taps.tapped(TappedToRecord(AudioKey(phone), _RATE, self._tick / _TICKS_A_SECOND))
        self.tapped.append(Tap(phone, phone in self._let_in, None if recording is None else recording.id.number))
        for each in self._recorded:
            each.is_tapped(phone, self._tick)
        if recording is not None:
            self._recorded.append(_Recorded(recording, phone=phone, from_tick=self._tick))
