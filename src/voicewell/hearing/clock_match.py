"""The Clock match (ADR 32), a part of Hearing with an interface of its own: where each moment of the session's clock
falls in each Phone's audio, drift included. Timing checks give a Phone a rough place, which narrows the search; its
sound, matched against the reference Phone's, gives the place hearing uses."""

import statistics
from dataclasses import dataclass, field

import torch

from voicewell.hearing.listener import RATE

# Starting values, each to be tuned on the Bench; unmeasured unless said (ADR 32;
# docs/research/clock-match-in-detail.md).
# A Phone getting ready is sent a timing check this often, in session seconds, while it sends audio.
CHECK_SECONDS = 1.0
# Only timing checks answered within this many seconds count, and of those the fastest fifth, but at least this many.
LONGEST_CHECK_SECONDS = 0.15
FEWEST_CHECKS = 3
# The sound is searched this many seconds either side of where a Phone is thought to be, beyond the timing checks'
# doubt.
SEARCH_SECONDS = 0.25
# The speech band the sound is matched on, in hertz (measured: docs/research/clock-match-on-real-phones.md).
SPEECH_BAND = (100.0, 4000.0)
# A match counts only when its peak stands this many standard deviations clear of the rest of the search.
PEAK_DEVIATIONS = 8.0
# A Phone getting ready has a window this long matched this often, in seconds; once placed, a longer one less often
# (measured: docs/research/clock-match-on-test-clips.md).
GETTING_READY_WINDOW_SECONDS, GETTING_READY_EVERY_SECONDS = 3.0, 1.0
PLACED_WINDOW_SECONDS, PLACED_EVERY_SECONDS = 10.0, 10.0
# A Phone's drift is fitted only once its matches span this many seconds, dropping matches this far off the line.
DRIFT_SPAN_SECONDS = 30.0
OFF_THE_LINE_SECONDS = 0.02
# A reference Phone that sends nothing for this many seconds is handed over.
HANDOVER_SECONDS = 10.0
# Of a Phone's audio, the latest this many seconds are kept while it gets ready; what is let go is never heard.
KEPT_SECONDS = 60.0


class PhoneAudio:
    """One Phone's Recording at RATE as it arrives, Missing audio held as silence, numbered from 0 at its first sample.

    The latest KEPT_SECONDS are kept, and anything before that only from `needed_from` on, which hearing sets once
    the Phone is placed; until then nothing older is kept.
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


@dataclass(frozen=True)
class _Line:
    """Where each moment of the session's clock falls in a Phone's audio: sample `start + pace * t` at session time
    t."""

    start: float
    pace: float

    def place(self, at: float) -> float:
        return self.start + self.pace * at

    def time(self, place: float) -> float:
        return (place - self.start) / self.pace


@dataclass
class _Phone:
    audio: PhoneAudio
    # When the Phone's own clock heard its first sample, in seconds.
    tapped_at: float
    heard_at: float
    line: _Line | None = None
    left: bool = False
    checks_sent: dict[int, float] = field(default_factory=dict)
    last_check_at: float | None = None
    # Each timing check that counts: its round trip, and how far the Phone's own clock read ahead of the session's.
    checks: list[tuple[float, float]] = field(default_factory=list)
    # How far the Phone's own clock reads ahead of the session's, by its fastest timing checks, and how far off that
    # may be, half the fastest round trip.
    clock_ahead: float | None = None
    doubt: float = 0.0
    # Each match: a sample of the Phone's audio and the session time its sound was heard at.
    matches: list[tuple[float, float]] = field(default_factory=list)
    next_match_end: int | None = None

    def rough_line(self) -> _Line | None:
        if self.clock_ahead is None:
            return None
        return _Line(-(self.tapped_at - self.clock_ahead) * RATE, RATE)


class ClockMatch:
    """Places every Phone of a session on the session's clock.

    The first Phone to tap while no Phone is the reference becomes it, placed by its tap's arrival: it defines the
    session's clock. Every other Phone gets ready until its sound is matched against the reference's, using its
    answers to the timing checks it is sent to narrow the search, and is placed from then on, its place following
    its drift as its sound is matched again. A reference that leaves, or sends nothing for HANDOVER_SECONDS, is
    handed over to the placed Phone still sending that was heard most recently, keeping the place and drift it had,
    so the session's clock never jumps.

    Times are session seconds, read by the caller from the session's clock and passed in, never going back.
    """

    def __init__(self) -> None:
        self._phones: dict[int, _Phone] = {}
        self._reference: _Phone | None = None
        self._checks_sent = 0

    def tapped(self, phone: int, audio: PhoneAudio, at: float, tapped_at: float) -> None:
        """Phone `phone` tapped to record, its tap arriving at `at`; its own clock heard its first sample at
        `tapped_at`. Its Recording arrives into `audio`, whose arrivals are passed on through `heard`."""
        matched = _Phone(audio, tapped_at, at)
        self._phones[phone] = matched
        if self._reference is None:
            self._reference = matched
            matched.line = _Line(-at * RATE, RATE)

    def heard(self, phone: int, at: float) -> None:
        """Phone `phone`'s audio grew at `at`; matches whatever can now be matched."""
        self._phones[phone].heard_at = at
        self._hand_over_a_silent_reference(at)
        for other in self._phones.values():
            self._match(other)

    def timing_check(self, phone: int, at: float) -> int | None:
        """The number of a timing check to send Phone `phone` now, at `at`, or None when none is due."""
        matched = self._phones[phone]
        if matched.line is not None or (
            matched.last_check_at is not None and at - matched.last_check_at < CHECK_SECONDS
        ):
            return None
        self._checks_sent += 1
        matched.checks_sent[self._checks_sent] = matched.last_check_at = at
        return self._checks_sent

    def answered(self, phone: int, number: int, phone_at: float, at: float) -> None:
        """Phone `phone` answered the timing check numbered `number`, its own clock reading `phone_at`, the answer
        arriving at `at`."""
        matched = self._phones[phone]
        sent_at = matched.checks_sent.pop(number)
        round_trip = at - sent_at
        if round_trip > LONGEST_CHECK_SECONDS:
            return
        matched.checks.append((round_trip, phone_at - (sent_at + round_trip / 2)))
        if len(matched.checks) >= FEWEST_CHECKS:
            fastest = sorted(matched.checks)[: max(FEWEST_CHECKS, len(matched.checks) // 5)]
            matched.clock_ahead = statistics.median(ahead for _, ahead in fastest)
            matched.doubt = fastest[0][0] / 2
            self._match(matched)

    def left(self, phone: int, at: float) -> None:
        """Phone `phone`'s Recording ended at `at`. Its place stays as it last was."""
        self._phones[phone].left = True
        self._hand_over_a_silent_reference(at)

    def placed(self, phone: int) -> bool:
        """Whether Phone `phone` is placed, which it stays from then on."""
        return self._phones[phone].line is not None

    def place(self, phone: int, at: float) -> int:
        """Where session time `at` falls in placed Phone `phone`'s audio, as the number of an exact sample. Asked again
        after more of the Phones' audio has arrived, it may differ by a few samples as the Phone's drift is followed,
        so a caller keeps a place it has used."""
        line = self._phones[phone].line
        assert line is not None, "only a placed Phone's audio has places on the session's clock"
        return round(line.place(at))

    def time(self, phone: int, place: float) -> float:
        """The session time at which placed Phone `phone`'s audio reaches sample number `place`."""
        line = self._phones[phone].line
        assert line is not None, "only a placed Phone's audio has a time on the session's clock"
        return line.time(place)

    def _hand_over_a_silent_reference(self, at: float) -> None:
        reference = self._reference
        if reference is None or not (reference.left or at - reference.heard_at > HANDOVER_SECONDS):
            return
        sending = [
            matched
            for matched in self._phones.values()
            if matched is not reference and matched.line is not None and not matched.left
        ]
        if sending:
            self._reference = max(sending, key=lambda matched: matched.heard_at)
        elif reference.left:
            self._reference = None

    def _match(self, matched: _Phone) -> None:
        reference = self._reference
        if reference is None or matched is reference or matched.left:
            return
        assert reference.line is not None
        while True:
            line = matched.line or matched.rough_line()
            if line is None:
                return
            window_seconds = GETTING_READY_WINDOW_SECONDS if matched.line is None else PLACED_WINDOW_SECONDS
            window = round(window_seconds * RATE)
            if matched.next_match_end is None or matched.next_match_end - window < matched.audio.first:
                matched.next_match_end = matched.audio.first + window
            end = matched.next_match_end
            if matched.audio.end < end:
                return
            search = SEARCH_SECONDS + (matched.doubt if matched.line is None else 0.0)
            start_at, end_at = line.time(end - window), line.time(end)
            # The reference's audio over the window and the search either side, on the reference's own samples.
            first, last = round(reference.line.place(start_at - search)), round(reference.line.place(end_at + search))
            if reference.audio.end < last and not reference.left:
                return
            if reference.audio.first <= first and last <= reference.audio.end:
                self._match_window(matched, line, reference.audio.between(first, last), first, start_at, end_at)
            every = GETTING_READY_EVERY_SECONDS if matched.line is None else PLACED_EVERY_SECONDS
            matched.next_match_end = end + round(every * RATE)

    def _match_window(
        self, matched: _Phone, line: _Line, heard: torch.Tensor, first: int, start_at: float, end_at: float
    ) -> None:
        """Matches the Phone's audio from `start_at` to `end_at`, by `line`, against the reference's `heard`, whose
        first sample is the reference's `first`, and adds the match if it counts."""
        reference = self._reference
        assert reference is not None and reference.line is not None
        # The Phone's window, laid on the reference's samples by where `line` thinks each moment falls in it, so only
        # how far `line` is off is left for the match to find.
        start = round(reference.line.place(start_at))
        places = torch.arange(start, round(reference.line.place(end_at)), dtype=torch.float64)
        times = (places - reference.line.start) / reference.line.pace
        window = matched.audio.at(line.start + line.pace * times)
        size = 1 << (len(heard) + len(window)).bit_length()
        frequencies = torch.fft.rfftfreq(size, 1 / RATE)
        cross = torch.fft.rfft(window, size).conj() * torch.fft.rfft(heard, size)
        in_band = (frequencies >= SPEECH_BAND[0]) & (frequencies <= SPEECH_BAND[1])
        weighted = torch.where(in_band, cross / (cross.abs() + 1e-12), 0)
        correlation = torch.fft.irfft(weighted, size)[: len(heard) - len(window) + 1]
        peak = int(correlation.argmax())
        rest = torch.cat([correlation[: max(0, peak - 2)], correlation[peak + 3 :]])
        if not correlation[peak] - rest.mean() > PEAK_DEVIATIONS * rest.std():
            return
        middle_at = (start_at + end_at) / 2
        late_by = reference.line.time(first + peak) - reference.line.time(start)
        matched.matches.append((line.place(middle_at), middle_at + late_by))
        matched.line = _fitted(matched.matches, matched.line)


def _fitted(matches: list[tuple[float, float]], last: _Line | None) -> _Line:
    """The line through `matches`, its drift fitted only once they span DRIFT_SPAN_SECONDS, dropping matches more
    than OFF_THE_LINE_SECONDS off it; before that, keeping the last drift, or none."""
    pace = RATE if last is None else last.pace
    times = [at for _, at in matches]
    if max(times) - min(times) < DRIFT_SPAN_SECONDS:
        return _Line(statistics.median(place - pace * at for place, at in matches), pace)
    line = _line_through(matches)
    for _ in range(2):
        line = _line_through(
            [(place, at) for place, at in matches if abs(line.time(place) - at) <= OFF_THE_LINE_SECONDS] or matches
        )
    return line


def _line_through(matches: list[tuple[float, float]]) -> _Line:
    """The straight line closest to `matches` by least squares."""
    pace, start = statistics.linear_regression([at for _, at in matches], [place for place, _ in matches])
    return _Line(start, pace)
