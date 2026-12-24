"""The Timeline, a part of Hearing with an interface of its own: every Phone's Recording laid on the session's clock,
converted to the models' rate in one place, placed by the Clock match, and the beats of the Hearing
grid placed in it. It alone holds each Phone's audio and decides how much of it is kept."""

import math
from array import array
from dataclasses import dataclass, field

import torch
import torchaudio.transforms

from voicewell.session.hearing.build import RATE
from voicewell.session.hearing.listener import Window
from voicewell.session.hearing.timeline.clock_match import ClockMatch

__all__ = [
    "CONVERTING_VERSION",
    "TIMES_HEARD",
    "WINDOW_SECONDS",
    "Beat",
    "Timeline",
]

# The Grid run's window, in seconds, and Times heard, which together set the Hearing grid's spacing. Measured on the
# Benchmark to show words soonest for the same words.
WINDOW_SECONDS = 4.0
TIMES_HEARD = 2
SPACING_SECONDS = WINDOW_SECONDS / TIMES_HEARD


# Of a Phone's audio, the latest this many seconds are kept, so that all it heard while it waited to be placed is heard, and
# another's that arrives late can still be matched with it. An unmeasured starting value.
KEPT_SECONDS = 60.0
# Raised with every change to what converting a Recording to RATE gives, which makes all Stored model outputs stale.
CONVERTING_VERSION = 1


@dataclass(frozen=True, order=True)
class Beat:
    """One beat of the Hearing grid, known by its place on it, `number`, beats falling one grid spacing apart from the
    session's start, beat 0, so the first heard is beat 1. Times are on the session's clock, in seconds from
    the session's start."""

    number: int

    @staticmethod
    def first_from(seconds: float) -> "Beat":
        """The first beat falling at `seconds` or after it."""
        return Beat(max(1, math.ceil(seconds / SPACING_SECONDS)))

    @property
    def at(self) -> float:
        """Where the beat falls: every Grid run at it has its window end there."""
        return self.number * SPACING_SECONDS

    @property
    def middle_to(self) -> float:
        """Where the beat's middle stretch ends: the grid spacing every Grid run at the beat hears mid-window. The beats'
        middle stretches cover the session's clock without gaps or overlaps."""
        return self.at - (WINDOW_SECONDS - SPACING_SECONDS) / 2

    @property
    def heard_to(self) -> float:
        """Up to where the session's clock is heard by no Grid run after this beat."""
        return self.at + SPACING_SECONDS - WINDOW_SECONDS

    def next(self) -> "Beat":
        """The beat after it."""
        return Beat(self.number + 1)


class Timeline:
    """Every Phone of a session on the session's clock, from its tap to record until it leaves, known by its Recording's
    name. It says which timing checks each needs, keeps its latest KEPT_SECONDS while it gets ready, and once placed hears it
    from the start of what was kept, beat by beat. Where a beat falls in its audio, once reached, never moves. Times are
    session seconds, passed in by the caller, never going back."""

    def __init__(self) -> None:
        self._clock_match = ClockMatch()
        self._phones: dict[str, _Phone] = {}

    def tapped(self, phone: str, rate: int, own_clock: float, at: float) -> None:
        """Phone `phone` tapped to record at `rate` samples a second, its own clock reading `own_clock` at the first, its tap
        arriving at `at`. All that arrives of it follows, then `left`."""
        timed = _Phone(_Converter(rate))
        self._phones[phone] = timed
        self._clock_match.tapped(phone, timed.audio, at, own_clock)
        self._start_hearing_placed()

    def heard(self, phone: str, samples: array[int], at: float) -> None:
        """`samples`, the next stretch of Phone `phone`'s Recording, arrived at `at`."""
        self._phones[phone].add(samples)
        self._clock_match.heard(phone, at)
        self._start_hearing_placed()

    def timing_check(self, phone: str, at: float) -> int | None:
        """The number of a timing check to send Phone `phone` now, at `at`, or None when none is due."""
        return self._clock_match.timing_check(phone, at)

    def answered(self, phone: str, number: int, own_clock: float, at: float) -> None:
        """Phone `phone`'s answer to the timing check numbered `number`, its own clock reading `own_clock`, arrived at `at`."""
        self._clock_match.answered(phone, number, own_clock, at)
        self._start_hearing_placed()

    def left(self, phone: str, at: float) -> None:
        """Phone `phone`'s Recording ended at `at`. Its places stay as they last were, and silence follows it up to a beat, so
        that all of it is heard."""
        timed = self._phones[phone]
        timed.left = True
        self._clock_match.left(phone, at)
        self._start_hearing_placed()
        assert timed.next_beat is not None, "a Phone that leaves is placed"
        beat, heard_to = timed.next_beat, timed.last_place
        while self.reached(phone, beat):
            beat, heard_to = beat.next(), timed.places[beat]
        if timed.audio.end > heard_to:
            timed.audio.add(torch.zeros(self._clock_match.place(phone, beat.at) - timed.audio.end))
        self._let_go_once_heard(phone, timed)

    def sending(self, phone: str) -> bool:
        """Whether Phone `phone`'s Recording hasn't ended."""
        return not self._phones[phone].left

    def keeps_up(self, phone: str, at: float) -> bool:
        """Whether Phone `phone` keeps up at `at`: its Recording hasn't ended, and its sound arrives soon after it is heard. All
        that waits for a Phone waits only while it does."""
        return self._clock_match.keeps_up(phone, at)

    def next_beat(self, phone: str) -> Beat | None:
        """The next beat Phone `phone` is heard at, or None while it gets ready. Once placed, it is heard from the start
        of the audio kept for it as it was placed, and its next beat moves on only by `window`."""
        return self._phones[phone].next_beat

    def reached(self, phone: str, beat: Beat) -> bool:
        """Whether placed Phone `phone`'s audio has reached `beat`, one not yet heard at, which it stays from then
        on."""
        timed = self._phones[phone]
        if beat in timed.places:
            return True
        place = self._clock_match.place(phone, beat.at)
        if timed.audio.end < place:
            return False
        timed.places[beat] = place
        return True

    def heard_until(self, phone: str) -> float:
        """Where the end of placed Phone `phone`'s audio so far falls on the session's clock."""
        return self._clock_match.time(phone, self._phones[phone].audio.end)

    def window(self, phone: str) -> Window:
        """Placed Phone `phone`'s Grid run at its next beat, which it has reached. Its next beat moves on."""
        timed = self._phones[phone]
        assert timed.next_beat is not None, "only a placed Phone is heard"
        beat = timed.next_beat
        timed.next_beat = beat.next()
        # Where the beat falls in the Phone's audio: an exact sample, which never moves once given.
        place = timed.places.pop(beat)
        timed.places = {later: at for later, at in timed.places.items() if later > beat}
        start = max(timed.heard_from, place - round(WINDOW_SECONDS * RATE))
        window = Window(
            phone,
            timed.audio.between(start, place),
            self._clock_match.time(phone, start),
            place - timed.last_place,
            beat.number,
            place,
        )
        timed.last_place = place
        # The next window starts a grid spacing after this one, give or take the few samples drift may move it.
        timed.audio.needed_from = start
        self._let_go_once_heard(phone, timed)
        return window

    def _let_go_once_heard(self, phone: str, timed: "_Phone") -> None:
        """Lets go of a Recording's audio once it has ended and no more of it will be heard."""
        assert timed.next_beat is not None, "a Phone that leaves is placed"
        if timed.left and not self.reached(phone, timed.next_beat):
            timed.audio.let_go()

    def _start_hearing_placed(self) -> None:
        for phone, timed in self._phones.items():
            if timed.next_beat is None and self._clock_match.placed(phone):
                self._start_hearing(phone, timed)

    def _start_hearing(self, phone: str, timed: "_Phone") -> None:
        # Once some was let go, as when much arrived at once, its first window is a full one, since only a Phone's first window-length of audio may
        # be heard in a shorter one.
        heard_from = timed.audio.first
        first_window_ends = heard_from + (round(WINDOW_SECONDS * RATE) if heard_from else 1)
        beat = Beat.first_from(self._clock_match.time(phone, first_window_ends))
        while self._clock_match.place(phone, beat.at) < first_window_ends:
            beat = beat.next()
        timed.next_beat = beat
        timed.heard_from = timed.last_place = timed.audio.needed_from = heard_from


class _PhoneAudio:
    """One Phone's Recording at RATE as it arrives, numbered from 0 at its first sample.
    The latest KEPT_SECONDS are kept, and once the Phone is heard, everything from `needed_from` on too."""

    def __init__(self) -> None:
        self.first = 0
        self.needed_from: int | None = None
        # Arrivals fill spare room after what is kept, never writing over it, so audio handed out never changes;
        # copying it all for each arrival was about a tenth of replaying a Clip on the Mac.
        self._room = torch.zeros(0)
        self._kept_from = 0
        self._kept = 0

    @property
    def _samples(self) -> torch.Tensor:
        return self._room[self._kept_from : self._kept_from + self._kept]

    @property
    def end(self) -> int:
        """The number of the sample after the last one arrived."""
        return self.first + self._kept

    def add(self, samples: torch.Tensor) -> None:
        """Adds `samples`, the next of the Recording, letting go of what is no longer kept."""
        after = self._kept_from + self._kept
        if after + len(samples) > len(self._room):
            room = torch.zeros(2 * (self._kept + len(samples)))
            room[: self._kept] = self._samples
            self._room, self._kept_from, after = room, 0, self._kept
        self._room[after : after + len(samples)] = samples
        self._kept += len(samples)
        keep_from = self.end - round(KEPT_SECONDS * RATE)
        if self.needed_from is not None:
            keep_from = min(keep_from, self.needed_from)
        if keep_from > self.first:
            self._kept_from += keep_from - self.first
            self._kept -= keep_from - self.first
            self.first = keep_from

    def let_go(self) -> None:
        """Lets go of all that is kept. What was handed out stays."""
        self.first, self._room, self._kept_from, self._kept = self.end, torch.zeros(0), 0, 0

    def between(self, start: int, end: int) -> torch.Tensor:
        """The samples numbered from `start` up to `end`, all of which are kept."""
        assert self.first <= start and end <= self.end, "hearing asked for audio that isn't kept"
        return self._samples[start - self.first : end - self.first]

    def at(self, places: torch.Tensor) -> torch.Tensor:
        """The audio at each of `places`, numbers of samples that may fall between two, each between kept samples."""
        # Kept just inside the last sample, so the one after it is never read.
        places = (places - self.first).clamp(0, len(self._samples) - 1.001)
        before = places.floor().long()
        between = (places - before).float()
        heard: torch.Tensor = self._samples[before] * (1 - between) + self._samples[before + 1] * between
        return heard


@dataclass
class _Phone:
    converter: "_Converter"
    audio: _PhoneAudio = field(default_factory=_PhoneAudio)
    left: bool = False
    # Once heard: its next beat, the first sample heard, where its last beat fell, and where each beat it has
    # reached but not yet been heard at falls.
    next_beat: Beat | None = None
    heard_from: int = 0
    last_place: int = 0
    places: dict[Beat, int] = field(default_factory=dict)

    def add(self, samples: array[int]) -> None:
        # From the bytes, about 25 times quicker than sample by sample; torch refuses no bytes at all.
        received = torch.frombuffer(samples, dtype=torch.int16) if samples else torch.zeros(0)
        self.audio.add(self.converter.convert(received.to(torch.float32) / 32768))


class _Converter:
    """Converts one Recording to RATE, stretch by stretch, giving exactly what converting it whole would."""

    # Samples kept either side of what is converted, past the converting filter's reach (about 19 at 48 kHz).
    CONTEXT = 64

    def __init__(self, rate: int) -> None:
        common = math.gcd(rate, RATE)
        self._block_in, self._block_out = rate // common, RATE // common
        self._context = self._block_in * math.ceil(self.CONTEXT / self._block_in)
        # Silence before the first sample, as converting the whole Recording would assume.
        self._pending = torch.zeros(self._context)
        # Its filter made once rather than for every stretch: about 4% of replaying a Clip on the Mac.
        self._resample = torchaudio.transforms.Resample(rate, RATE, dtype=torch.float32)

    def convert(self, samples: torch.Tensor) -> torch.Tensor:
        """`samples`, the next of the Recording at its own rate, as the next of it at RATE that are ready, which lag
        behind by a few milliseconds."""
        self._pending = torch.cat([self._pending, samples])
        ready = (len(self._pending) - 2 * self._context) // self._block_in * self._block_in
        if ready <= 0:
            return torch.zeros(0)
        converted: torch.Tensor = self._resample(self._pending[: ready + 2 * self._context])
        skip = self._context // self._block_in * self._block_out
        self._pending = self._pending[ready:]
        return converted[skip : skip + ready // self._block_in * self._block_out]
