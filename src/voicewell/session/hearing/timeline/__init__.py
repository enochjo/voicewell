import math
from array import array
from dataclasses import dataclass, field

import torch
import torchaudio.transforms

from voicewell.session.hearing.beats import WINDOW_SECONDS, Beat
from voicewell.session.hearing.build import RATE
from voicewell.session.hearing.listener import Window
from voicewell.session.hearing.timeline.clock_match import ClockMatch

__all__ = [
    "CONVERTING_VERSION",
    "Timeline",
]

_KEPT_SECONDS = 60.0
CONVERTING_VERSION = 1


class Timeline:
    def __init__(self) -> None:
        self._clock_match = ClockMatch()
        self._phones: dict[str, _TimedPhone] = {}

    def tapped(self, phone: str, rate: int, own_clock: float, *, at: float) -> None:
        timed = _TimedPhone(_Converter(rate))
        self._phones[phone] = timed
        self._clock_match.tapped(phone, timed.audio, at, tapped_at=own_clock)
        self._start_hearing_placed()

    def heard(self, phone: str, samples: array[int], at: float) -> None:
        self._phones[phone].add(samples)
        self._clock_match.heard(phone, at)
        self._start_hearing_placed()

    def timing_check(self, phone: str, at: float) -> int | None:
        return self._clock_match.timing_check(phone, at)

    def answered(self, phone: str, number: int, own_clock: float, *, at: float) -> None:
        self._clock_match.answered(phone, number, own_clock, at=at)
        self._start_hearing_placed()

    def left(self, phone: str, at: float) -> None:
        timed = self._phones[phone]
        timed.converter = None
        self._clock_match.left(phone, at)
        self._start_hearing_placed()
        run = self._next_run(phone)
        beat, heard_to = run.beat, run.last_place
        while self.reached(phone, beat):
            beat, heard_to = beat.next(), run.places[beat]
        if timed.audio.end > heard_to:
            timed.audio.add(torch.zeros(self._clock_match.place(phone, beat.at) - timed.audio.end))
        self._let_go_once_heard(phone, timed)

    def sending(self, phone: str) -> bool:
        return self._phones[phone].converter is not None

    def keeps_up(self, phone: str, at: float) -> bool:
        return self._clock_match.keeps_up(phone, at)

    def placed(self, phone: str) -> bool:
        return self._phones[phone].next_run is not None

    def next_beat(self, phone: str) -> Beat:
        return self._next_run(phone).beat

    def reached(self, phone: str, beat: Beat) -> bool:
        places = self._next_run(phone).places
        if beat in places:
            return True
        place = self._clock_match.place(phone, beat.at)
        if self._phones[phone].audio.end < place:
            return False
        places[beat] = place
        return True

    def heard_until(self, phone: str) -> float:
        return self._clock_match.time(phone, self._phones[phone].audio.end)

    def window(self, phone: str) -> Window:
        timed, run = self._phones[phone], self._next_run(phone)
        beat = run.beat
        run.beat = beat.next()
        place = run.places.pop(beat)
        run.places = {later: at for later, at in run.places.items() if later > beat}
        start = max(run.heard_from, place - round(WINDOW_SECONDS * RATE))
        window = Window(
            phone,
            timed.audio.between(start, end=place),
            self._clock_match.time(phone, start),
            place - run.last_place,
            beat.number,
            place,
        )
        run.last_place = place
        timed.audio.needed_from = start
        self._let_go_once_heard(phone, timed)
        return window

    def _next_run(self, phone: str) -> "_NextRun":
        run = self._phones[phone].next_run
        assert run is not None, "only a placed Phone is heard"
        return run

    def _let_go_once_heard(self, phone: str, timed: "_TimedPhone") -> None:
        if not self.sending(phone) and not self.reached(phone, self.next_beat(phone)):
            timed.audio.let_go()

    def _start_hearing_placed(self) -> None:
        for phone, timed in self._phones.items():
            if timed.next_run is None and self._clock_match.placed(phone):
                self._start_hearing(phone, timed)

    def _start_hearing(self, phone: str, timed: "_TimedPhone") -> None:
        heard_from = timed.audio.first
        first_window_ends = heard_from + (round(WINDOW_SECONDS * RATE) if heard_from else 1)
        beat = Beat.first_from(self._clock_match.time(phone, first_window_ends))
        while self._clock_match.place(phone, beat.at) < first_window_ends:
            beat = beat.next()
        timed.next_run = _NextRun(beat, heard_from, last_place=heard_from)
        timed.audio.needed_from = heard_from


class _PhoneAudio:
    def __init__(self) -> None:
        self.first = 0
        self.needed_from: int | None = None
        self._room = torch.zeros(0)
        self._kept_from = 0
        self._kept = 0

    @property
    def _samples(self) -> torch.Tensor:
        return self._room[self._kept_from : self._kept_from + self._kept]

    @property
    def end(self) -> int:
        return self.first + self._kept

    def add(self, samples: torch.Tensor) -> None:
        after = self._kept_from + self._kept
        if after + len(samples) > len(self._room):
            room = torch.zeros(2 * (self._kept + len(samples)))
            room[: self._kept] = self._samples
            self._room, self._kept_from, after = room, 0, self._kept
        self._room[after : after + len(samples)] = samples
        self._kept += len(samples)
        keep_from = self.end - round(_KEPT_SECONDS * RATE)
        if self.needed_from is not None:
            keep_from = min(keep_from, self.needed_from)
        if keep_from > self.first:
            self._kept_from += keep_from - self.first
            self._kept -= keep_from - self.first
            self.first = keep_from

    def let_go(self) -> None:
        self.first, self._room, self._kept_from, self._kept = self.end, torch.zeros(0), 0, 0

    def between(self, start: int, *, end: int) -> torch.Tensor:
        assert self.first <= start, "hearing asked for audio that isn't kept any more"
        assert end <= self.end, "hearing asked for audio that hasn't come yet"
        return self._samples[start - self.first : end - self.first]

    def at(self, places: torch.Tensor) -> torch.Tensor:
        places = (places - self.first).clamp(0, len(self._samples) - 1.001)
        before = places.floor().long()
        between = (places - before).float()
        heard: torch.Tensor = self._samples[before] * (1 - between) + self._samples[before + 1] * between
        return heard


@dataclass
class _NextRun:
    beat: Beat
    heard_from: int
    last_place: int
    places: dict[Beat, int] = field(default_factory=dict)


@dataclass
class _TimedPhone:
    converter: "_Converter | None"
    audio: _PhoneAudio = field(default_factory=_PhoneAudio)
    next_run: _NextRun | None = None

    def add(self, samples: array[int]) -> None:
        assert self.converter is not None, "a Recording that has ended hears nothing more"
        received = torch.frombuffer(samples, dtype=torch.int16) if samples else torch.zeros(0)
        self.audio.add(self.converter.convert(received.to(torch.float32) / 32768))


class _Converter:
    CONTEXT = 64

    def __init__(self, rate: int) -> None:
        common = math.gcd(rate, RATE)
        self._block_in, self._block_out = rate // common, RATE // common
        self._context = self._block_in * math.ceil(self.CONTEXT / self._block_in)
        self._pending = torch.zeros(self._context)
        self._resample = torchaudio.transforms.Resample(rate, RATE, dtype=torch.float32)

    def convert(self, samples: torch.Tensor) -> torch.Tensor:
        self._pending = torch.cat([self._pending, samples])
        ready = (len(self._pending) - 2 * self._context) // self._block_in * self._block_in
        if ready <= 0:
            return torch.zeros(0)
        converted: torch.Tensor = self._resample(self._pending[: ready + 2 * self._context])
        skip = self._context // self._block_in * self._block_out
        self._pending = self._pending[ready:]
        return converted[skip : skip + ready // self._block_in * self._block_out]
