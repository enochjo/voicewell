"""The Clock match, the part of the Timeline that learns where each moment of the session's clock falls in each
Phone's audio, drift included. Timing checks give a Phone a rough place, which narrows the search; its sound, matched
against the reference Phone's, gives the place the Timeline uses. Only the Timeline uses it."""

import statistics
from dataclasses import dataclass, field
from typing import Protocol

import torch

from voicewell.session.hearing.build import RATE

# Starting values, each to be tuned on the Benchmark; unmeasured unless said.

# A Phone getting ready is sent a timing check this often, in session seconds, while it sends audio.
CHECK_SECONDS = 1.0
# Of the timing checks answered within this many seconds, the fastest fifth count, but at least this many.
LONGEST_CHECK_SECONDS = 0.15
FEWEST_CHECKS = 3
# How long a Phone waits to be matched before its timing checks place it, up to 0.12 s off in random rooms near the session
# and 0.35 s in far ones. The Test set's Clips wait up to 11.3 s, and are to be placed as when they were heard.
UNMATCHED_SECONDS = 12.0
# The sound is searched this many seconds either side of where a Phone is thought to be, beyond the timing checks'
# doubt.
SEARCH_SECONDS = 0.25
# The speech band the sound is matched on, in hertz (measured on real phones).
SPEECH_BAND = (100.0, 4000.0)
# A match counts only when its peak stands this many standard deviations clear of the rest of the search.
PEAK_DEVIATIONS = 8.0
# The rest of the search leaves out the peak and this many samples either side of it.
PEAK_HALF_WIDTH = 2
# Until its first match a Phone has a window this long matched this often, in seconds; from then on, a longer one less often
# (measured on the Test set's Clips).
FIRST_WINDOW_SECONDS, FIRST_EVERY_SECONDS = 3.0, 1.0
LATER_WINDOW_SECONDS, LATER_EVERY_SECONDS = 10.0, 10.0
# A Phone's drift is fitted only once its matches span this many seconds, dropping matches this far off the line.
DRIFT_SPAN_SECONDS = 30.0
OFF_THE_LINE_SECONDS = 0.02
# A Phone keeps up while its latest sound was heard at most this many seconds ago. One whose lost connection isn't known of
# yet doesn't, and nobody waits for it.
KEEPS_UP_SECONDS = 1.0


class Audio(Protocol):
    """What the Clock match reads of one Phone's Recording at RATE, numbered from 0 at its first sample: from `first`
    up to `end` is kept, and it only grows."""

    @property
    def first(self) -> int: ...

    @property
    def end(self) -> int: ...

    def between(self, start: int, end: int) -> torch.Tensor:
        """The samples numbered from `start` up to `end`, all of which are kept."""
        ...

    def at(self, places: torch.Tensor) -> torch.Tensor:
        """The audio at each of `places`, numbers of samples that may fall between two, each between kept samples."""
        ...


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
    audio: Audio
    # When the Phone's own clock heard its first sample, in seconds.
    tapped_at: float
    # The latest its first sample can have been heard, by what has arrived so far.
    began_by: float
    line: _Line | None = None
    left: bool = False
    checks_sent: dict[int, float] = field(default_factory=dict)
    last_check_at: float | None = None
    # Each timing check answered: its round trip, and how far the Phone's own clock read ahead of the session's.
    checks: list[tuple[float, float]] = field(default_factory=list)
    # How far the Phone's own clock reads ahead of the session's, by the timing checks that count, and how far off that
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

    def line_by_arrival(self) -> _Line:
        return _Line(-self.began_by * RATE, RATE)

    def behind(self, at: float) -> float:
        """How many seconds before `at` its latest sound to have arrived was heard."""
        return at - (self.line or self.line_by_arrival()).time(self.audio.end)

    def keeps_up(self, at: float) -> bool:
        return not self.left and self.behind(at) <= KEEPS_UP_SECONDS


class ClockMatch:
    """Places every Phone of a session on its clock. One that keeps up is the reference, and keeps the clock. Every other
    is placed once its sound matches the reference's, or without a match once it has waited long enough, and then follows its
    drift. Times never go back. A Phone is first `tapped`; after `left`, it is always `placed`."""

    def __init__(self) -> None:
        self._phones: dict[str, _Phone] = {}
        self._reference: _Phone | None = None
        self._checks_sent = 0

    def tapped(self, phone: str, audio: Audio, at: float, tapped_at: float) -> None:
        """Phone `phone` tapped to record, its tap arriving at `at`; its own clock heard its first sample at
        `tapped_at`. Its Recording arrives into `audio`, whose arrivals are passed on through `heard`."""
        self._phones[phone] = _Phone(audio, tapped_at, began_by=at)
        self._keep_a_reference(at)

    def heard(self, phone: str, at: float) -> None:
        """Phone `phone`'s audio grew at `at`; matches whatever can now be matched."""
        matched = self._phones[phone]
        matched.began_by = min(matched.began_by, at - matched.audio.end / RATE)
        self._keep_a_reference(at)
        for other in self._phones.values():
            self._match(other)
        # A reference that is muted, or in another room, never gives a match.
        if at - matched.began_by >= UNMATCHED_SECONDS:
            self._place(matched)

    def timing_check(self, phone: str, at: float) -> int | None:
        """The number of a timing check to send Phone `phone` now, at `at`, or None when none is due."""
        matched = self._phones[phone]
        if matched.line is not None or (
            matched.last_check_at is not None and at - matched.last_check_at < CHECK_SECONDS
        ):
            return None
        self._checks_sent += 1
        matched.checks_sent[self._checks_sent] = matched.last_check_at = at
        return self._checks_sent

    def answered(self, phone: str, number: int, phone_at: float, at: float) -> None:
        """Phone `phone` answered the timing check numbered `number`, its own clock reading `phone_at`, the answer
        arriving at `at`."""
        matched = self._phones[phone]
        sent_at = matched.checks_sent.pop(number)
        round_trip = at - sent_at
        matched.checks.append((round_trip, phone_at - (sent_at + round_trip / 2)))
        quick = sorted(check for check in matched.checks if check[0] <= LONGEST_CHECK_SECONDS)
        if matched.line is None and len(quick) >= FEWEST_CHECKS:
            fastest = quick[: max(FEWEST_CHECKS, len(quick) // 5)]
            matched.clock_ahead = statistics.median(ahead for _, ahead in fastest)
            matched.doubt = fastest[0][0] / 2
            self._match(matched)

    def left(self, phone: str, at: float) -> None:
        """Phone `phone`'s Recording ended at `at`. Its place stays as it last was, or is made now."""
        self._place(self._phones[phone])
        self._phones[phone].left = True
        self._keep_a_reference(at)

    def placed(self, phone: str) -> bool:
        """Whether Phone `phone` is placed, which it stays from then on."""
        return self._phones[phone].line is not None

    def place(self, phone: str, at: float) -> int:
        """Where session time `at` falls in placed Phone `phone`'s audio, as an exact sample. It may move by a few
        samples as more audio follows the Phone's drift, so a caller keeps a place it has used."""
        line = self._phones[phone].line
        assert line is not None, "only a placed Phone's audio has places on the session's clock"
        return round(line.place(at))

    def time(self, phone: str, place: float) -> float:
        """The session time at which placed Phone `phone`'s audio reaches sample number `place`."""
        line = self._phones[phone].line
        assert line is not None, "only a placed Phone's audio has a time on the session's clock"
        return line.time(place)

    def keeps_up(self, phone: str, at: float) -> bool:
        """Whether Phone `phone` keeps up at `at`: its Recording hasn't ended, and its sound arrives soon after it is heard."""
        return self._phones[phone].keeps_up(at)

    def _keep_a_reference(self, at: float) -> None:
        """Once the reference no longer keeps up, makes one that does the reference: one already placed, so the clock never
        jumps, or else the one that has waited longest."""
        if self._reference is not None and self._reference.keeps_up(at):
            return
        others = [matched for matched in self._phones.values() if matched.keeps_up(at)]
        if placed := [matched for matched in others if matched.line is not None]:
            self._reference = min(placed, key=lambda matched: matched.behind(at))
        elif others:
            self._place(others[0])
            self._reference = others[0]

    def _place(self, matched: _Phone) -> None:
        """Places `matched`, unless it is placed, though its sound wasn't matched so far: by its sound after all, if its fastest
        timing check, too slow to count, now shows where to search; else by its timing checks; else by when it arrived."""
        if matched.line is None and matched.clock_ahead is None and matched.checks:
            round_trip, matched.clock_ahead = min(matched.checks)
            matched.doubt = round_trip / 2
            if self._reference is not None:
                self._match(matched)
        matched.line = matched.line or matched.rough_line() or matched.line_by_arrival()

    def _match(self, matched: _Phone) -> None:
        reference = self._reference
        assert reference is not None and reference.line is not None, "the first Phone to tap is the reference"
        if matched is reference or matched.left:
            return
        while True:
            line = matched.line or matched.rough_line()
            if line is None:
                return
            first_match = not matched.matches
            window_seconds = FIRST_WINDOW_SECONDS if first_match else LATER_WINDOW_SECONDS
            window = round(window_seconds * RATE)
            if matched.next_match_end is None or matched.next_match_end - window < matched.audio.first:
                matched.next_match_end = matched.audio.first + window
            end = matched.next_match_end
            if matched.audio.end < end:
                return
            search = SEARCH_SECONDS + (matched.doubt if first_match else 0.0)
            start_at, end_at = line.time(end - window), line.time(end)
            # The reference's audio over the window and the search either side, on the reference's own samples.
            first, last = round(reference.line.place(start_at - search)), round(reference.line.place(end_at + search))
            if reference.audio.end < last and not reference.left:
                return
            if reference.audio.first <= first and last <= reference.audio.end:
                self._match_window(matched, line, reference.audio.between(first, last), first, start_at, end_at)
            every = FIRST_EVERY_SECONDS if not matched.matches else LATER_EVERY_SECONDS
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
        rest = torch.cat([correlation[: max(0, peak - PEAK_HALF_WIDTH)], correlation[peak + PEAK_HALF_WIDTH + 1 :]])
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
        on_the_line = [(place, at) for place, at in matches if abs(line.time(place) - at) <= OFF_THE_LINE_SECONDS]
        # A line needs two matches: with fewer left on it, every match is kept.
        line = _line_through(on_the_line if len(on_the_line) >= 2 else matches)
    return line


def _line_through(matches: list[tuple[float, float]]) -> _Line:
    """The straight line closest to `matches` by least squares."""
    pace, start = statistics.linear_regression([at for _, at in matches], [place for place, _ in matches])
    return _Line(start, pace)
