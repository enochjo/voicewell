"""The Timeline, a part of Hearing with an interface of its own: every Phone's Recording laid on the session's clock,
converted to the models' rate in one place, placed by the Clock match, and the beats of the Hearing
grid placed in it. It alone holds each Phone's audio and decides how much of it is kept."""

import math
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

import torch
import torchaudio.transforms

from voicewell.candidates import TODAY
from voicewell.hearing.listener import RATE, Window
from voicewell.hearing.timeline.clock_match import ClockMatch
from voicewell.phone_link import AudioFrame, Recording, TimingCheckAnswered

__all__ = [
    "CONVERTING_VERSION",
    "SPACING_SECONDS",
    "WINDOW_SECONDS",
    "Beat",
    "JumpedPastAwayLimit",
    "Levels",
    "MissingAudio",
    "Timeline",
    "hearing_times",
]

# The Grid run's window, in seconds, and Times heard, which together set the Hearing grid's spacing. Chosen on the
# Bench as showing words soonest for the same words (docs/research/windows-and-speech-models.md).
WINDOW_SECONDS = 4.0
TIMES_HEARD = TODAY.times_heard
SPACING_SECONDS = WINDOW_SECONDS / TIMES_HEARD


@contextmanager
def hearing_times(times_heard: int) -> Iterator[None]:
    """Every session in this process hears each moment `times_heard` times, its Hearing grid spaced to match, until
    the block ends: a candidate build's beat on the Bench (spec #531), never a live session's."""
    # shortcut: the beat is a module setting changed for the whole process, as passing it in would thread it through
    # the Played table, a session's startup, Hearing, the Timeline and every Beat; upgrade if a faster beat is adopted
    # or two beats must play in one process at once.
    global TIMES_HEARD, SPACING_SECONDS
    before = TIMES_HEARD
    TIMES_HEARD, SPACING_SECONDS = times_heard, WINDOW_SECONDS / times_heard
    try:
        yield
    finally:
        TIMES_HEARD, SPACING_SECONDS = before, WINDOW_SECONDS / before


# Of a Phone's audio, the latest this many seconds are kept while it gets ready; what is let go is never heard. An
# unmeasured starting value.
KEPT_SECONDS = 60.0
# Raised with every change to what converting a Recording to RATE gives, which makes every Recorded hearing stale.
CONVERTING_VERSION = 1
# How long each of a Phone's levels is measured over, in samples at RATE: 20 ms. An unmeasured starting value.
LEVEL_SAMPLES = round(0.02 * RATE)
# The Away limit, in seconds: audio that jumps further ahead than this ends its Recording rather than being made
# silence, so a session never holds hours of made-up audio (#493).
AWAY_LIMIT_SECONDS = 10 * 60
# The power given to silence, -100 dB below full scale, so that every level has a decibel value.
SILENCE_POWER = 1e-10


class JumpedPastAwayLimit(Exception):
    """A Phone's Recording jumped further ahead than the Away limit, so it has ended as if its Phone had left."""


@dataclass(frozen=True)
class MissingAudio:
    """A stretch of Phone `phone`'s Recording with no audio, from `start` to `end` on the session's clock, in seconds
    from the session's start. It is heard as silence."""

    phone: str
    start: float
    end: float


@dataclass(frozen=True)
class Levels:
    """How loud Phone `phone`'s audio was from `start` to `end` on the session's clock, in seconds from the session's
    start: the power, not in decibels, of each of the short stretches one after another spread evenly from `start` to
    `end`. Measured here, where the audio is, and judged by the Transcript."""

    phone: str
    start: float
    end: float
    powers: tuple[float, ...]


@dataclass(frozen=True, order=True)
class Beat:
    """One beat of the Hearing grid, known by its place on it, `number`, beats falling one grid spacing apart from the
    session's start, beat 0, so the first heard is beat 1 (#327). Times are on the session's clock, in seconds from
    the session's start."""

    number: int

    @staticmethod
    def first_from(seconds: float) -> "Beat":
        """The first beat falling at `seconds` or after it."""
        return Beat(max(1, math.ceil(seconds / SPACING_SECONDS)))

    @staticmethod
    def hearing_in_its_middle(seconds: float) -> "Beat":
        """The beat whose middle stretch holds `seconds`."""
        return Beat(math.floor((seconds + (WINDOW_SECONDS - SPACING_SECONDS) / 2) / SPACING_SECONDS) + 1)

    @property
    def at(self) -> float:
        """Where the beat falls: every Grid run at it has its window end there."""
        return self.number * SPACING_SECONDS

    @property
    def middle_from(self) -> float:
        """Where the beat's middle stretch starts: the stretch, one grid spacing long, that every Grid run at the beat
        hears in the middle of its window. One beat's middle stretch ends where the next one's starts, so
        together they cover the session's clock without gaps or overlaps."""
        return self.middle_to - SPACING_SECONDS

    @property
    def middle_to(self) -> float:
        """Where the beat's middle stretch ends."""
        return self.at - (WINDOW_SECONDS - SPACING_SECONDS) / 2

    def next(self) -> "Beat":
        """The beat after it."""
        return Beat(self.number + 1)


class Timeline:
    """Every Phone of a session on the session's clock, from its tap to record until it leaves.

    It takes each Phone's arrivals as they come and sends the Phone the timing checks the Clock match needs. A Phone
    gets ready until the Clock match places it, its latest KEPT_SECONDS of audio kept meanwhile, and once placed it is
    heard from the start of what was kept, at each beat of the Hearing grid in turn from its first. Asked about a
    placed Phone at a beat, it answers whether the Phone's audio has reached it and, once it has, the Phone's Grid run
    there, with the Missing audio and levels that go with it. Where a beat falls in a Phone's audio, once the Phone
    has reached it, never moves; audio a Phone's Grid run at its next beat may still need is kept.

    Phones are known by the names of their Recordings, each a name of its own. Times are session seconds, read by the caller from the session's clock and
    passed in, never going back.
    """

    def __init__(self) -> None:
        self._clock_match = ClockMatch()
        self._phones: dict[str, _Phone] = {}

    async def tapped(self, recording: Recording, at: float) -> None:
        """The Phone of `recording` tapped to record it, its tap arriving at `at`. Every arrival of `recording` is
        passed on through `arrived` and its end through `left`, by its name."""
        phone = recording.name
        timed = _Phone(recording, _Converter(recording.rate))
        self._phones[phone] = timed
        self._clock_match.tapped(phone, timed.audio, at, recording.at)
        await self._after_arrival(phone, at)

    async def arrived(self, phone: str, arrival: AudioFrame | TimingCheckAnswered, at: float) -> None:
        """`arrival`, the next of Phone `phone`'s Recording, arrived at `at`. Raises JumpedPastAwayLimit, taking
        none of it, for a stretch whose first sample lies more than the Away limit past where the Recording had
        reached; a shorter jump is Missing audio."""
        match arrival:
            case AudioFrame():
                self._phones[phone].add(arrival)
                self._clock_match.heard(phone, at)
            case TimingCheckAnswered(number, phone_at):
                self._clock_match.answered(phone, number, phone_at, at)
        await self._after_arrival(phone, at)

    def left(self, phone: str, at: float) -> None:
        """Phone `phone`'s Recording ended at `at`. Its places stay as they last were."""
        self._phones[phone].left = True
        self._clock_match.left(phone, at)

    def sending(self, phone: str) -> bool:
        """Whether Phone `phone`'s Recording hasn't ended."""
        return not self._phones[phone].left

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

    def window(self, phone: str) -> tuple[Window, tuple[MissingAudio, ...], Levels]:
        """Placed Phone `phone`'s Grid run at its next beat, which it has reached, not yet heard; the Missing
        audio in its audio that starts within the beat's middle stretch or after it in the window, a stretch after it
        given again at the next beat; and its levels since its last beat, or since it was first heard. Its next beat is
        then the one after."""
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
        levels = _measured(
            phone,
            self._clock_match.time(phone, timed.last_place),
            self._clock_match.time(phone, place),
            window.samples[len(window.samples) - window.diarizer_owed :],
        )
        timed.last_place = place
        # The next window starts a grid spacing after this one, give or take the few samples drift may move it.
        timed.audio.needed_from = start
        missing = [
            MissingAudio(phone, self._clock_match.time(phone, first), self._clock_match.time(phone, end))
            for first, end in timed.missing
        ]
        # Missing audio that starts before this middle stretch can't start in a later one.
        timed.missing = [
            (first, end)
            for (first, end), gap in zip(timed.missing, missing, strict=True)
            if gap.start >= beat.middle_to
        ]
        return window, tuple(gap for gap in missing if beat.middle_from <= gap.start < beat.at), levels

    async def _after_arrival(self, phone: str, at: float) -> None:
        """Starts hearing every Phone placed since last asked, and sends Phone `phone` a timing check if one is due."""
        for placed, timed in self._phones.items():
            if timed.next_beat is None and self._clock_match.placed(placed):
                self._start_hearing(placed, timed)
        if (number := self._clock_match.timing_check(phone, at)) is not None:
            await self._phones[phone].recording.check_timing(number)

    def _start_hearing(self, phone: str, timed: "_Phone") -> None:
        # Once some was let go, its first window is a full one, since only a Phone's first window-length of audio may
        # be heard in a shorter one.
        heard_from = timed.audio.first
        first_window_ends = heard_from + (round(WINDOW_SECONDS * RATE) if heard_from else 1)
        beat = Beat.first_from(self._clock_match.time(phone, first_window_ends))
        while self._clock_match.place(phone, beat.at) < first_window_ends:
            beat = beat.next()
        timed.next_beat = beat
        timed.heard_from = timed.last_place = timed.audio.needed_from = heard_from


class _PhoneAudio:
    """One Phone's Recording at RATE as it arrives, Missing audio held as silence, numbered from 0 at its first sample.

    The latest KEPT_SECONDS are kept, and anything before that only from `needed_from` on, which is set once the
    Phone is heard; until then nothing older is kept.
    """

    def __init__(self) -> None:
        self.first = 0
        self.needed_from: int | None = None
        # What is kept sits in `_room` from `_kept_from` on, with room after it for more to arrive: copying everything
        # kept for each arrival was about a tenth of replaying a Test clip on the Mac (#105). Arrivals fill the room
        # and never write over what is kept, so audio already handed out never changes.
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
    recording: Recording
    converter: "_Converter"
    audio: _PhoneAudio = field(default_factory=_PhoneAudio)
    # Of the Phone's Recording at its own rate, how many samples have arrived, Missing audio included.
    received: int = 0
    # Each stretch of Missing audio not yet handed out, by the numbers of its first sample and the one after it in
    # `audio`.
    missing: list[tuple[int, int]] = field(default_factory=list)
    left: bool = False
    # Once heard: its next beat, the first sample heard, where its last beat fell, and where each beat it has
    # reached but not yet been heard at falls.
    next_beat: Beat | None = None
    heard_from: int = 0
    last_place: int = 0
    places: dict[Beat, int] = field(default_factory=dict)

    def add(self, frame: AudioFrame) -> None:
        gap = frame.first_sample - self.received
        assert gap >= 0, "a Phone sends its audio in the order heard"
        if gap > AWAY_LIMIT_SECONDS * self.converter.rate:
            raise JumpedPastAwayLimit(f"its audio jumped {gap / self.converter.rate:,.0f} s ahead, past the Away limit")
        if gap:
            self.missing.append(
                (
                    round(self.received * RATE / self.converter.rate),
                    round(frame.first_sample * RATE / self.converter.rate),
                )
            )
        # From the bytes, about 25 times quicker than sample by sample; torch refuses an empty frame's bytes.
        received = torch.frombuffer(frame.samples, dtype=torch.int16) if frame.samples else torch.zeros(0)
        samples = torch.cat([torch.zeros(gap), received.to(torch.float32) / 32768])
        self.received = frame.first_sample + len(frame.samples)
        self.audio.add(self.converter.convert(samples))


class _Converter:
    """Converts one Recording to RATE, stretch by stretch, giving exactly what converting it whole would."""

    # Samples kept either side of what is converted, past the converting filter's reach (about 19 at 48 kHz).
    CONTEXT = 64

    def __init__(self, rate: int) -> None:
        common = math.gcd(rate, RATE)
        self.rate = rate
        self._block_in, self._block_out = rate // common, RATE // common
        self._context = self._block_in * math.ceil(self.CONTEXT / self._block_in)
        # Silence before the first sample, as converting the whole Recording would assume.
        self._pending = torch.zeros(self._context)
        # Its filter made once rather than for every stretch: about 4% of replaying a Test clip on the Mac (#105).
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


def _measured(phone: str, start: float, end: float, samples: torch.Tensor) -> Levels:
    """The levels of Phone `phone`'s `samples`, at the models' rate, which fall from `start` to `end`."""
    return Levels(
        phone,
        start,
        end,
        tuple(
            max(SILENCE_POWER, samples[first : first + LEVEL_SAMPLES].square().mean().item())
            for first in range(0, len(samples), LEVEL_SAMPLES)
        ),
    )
