import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import torch

from voicewell.session.hearing.build import RATE

_CHECK_SECONDS = 1.0
_LONGEST_CHECK_SECONDS = 0.15
_FEWEST_CHECKS = 3
_UNMATCHED_SECONDS = 12.0
_SEARCH_SECONDS = 0.25
_SPEECH_BAND = (100.0, 4000.0)
_PEAK_DEVIATIONS = 8.0
_PEAK_HALF_WIDTH = 2
_FIRST_WINDOW_SECONDS, _FIRST_EVERY_SECONDS = 3.0, 1.0
_LATER_WINDOW_SECONDS, _LATER_EVERY_SECONDS = 10.0, 10.0
_DRIFT_SPAN_SECONDS = 30.0
_OFF_THE_LINE_SECONDS = 0.02
_TIMES_REFITTED = 2
_FEWEST_ON_A_LINE = 2
_KEEPS_UP_SECONDS = 1.0


class Audio(Protocol):
    @property
    def first(self) -> int: ...

    @property
    def end(self) -> int: ...

    def between(self, start: int, *, end: int) -> torch.Tensor: ...

    def at(self, places: torch.Tensor) -> torch.Tensor: ...


@dataclass(frozen=True)
class _Line:
    start: float
    pace: float

    def place(self, at: float) -> float:
        return self.start + self.pace * at

    def time(self, place: float) -> float:
        return (place - self.start) / self.pace


@dataclass(frozen=True)
class _PhoneClock:
    ahead: float
    doubt: float


@dataclass(frozen=True, order=True)
class _Check:
    round_trip: float
    ahead: float


@dataclass(frozen=True)
class _Match:
    place: float
    at: float


class _TimingChecks:
    def __init__(self) -> None:
        self._sent: dict[int, float] = {}
        self._last_sent_at: float | None = None
        self._answered: list[_Check] = []

    def due(self, at: float) -> bool:
        return self._last_sent_at is None or at - self._last_sent_at >= _CHECK_SECONDS

    def send(self, number: int, at: float) -> None:
        self._sent[number] = self._last_sent_at = at

    def answer(self, number: int, phone_at: float, *, at: float) -> None:
        sent_at = self._sent.pop(number)
        round_trip = at - sent_at
        self._answered.append(_Check(round_trip, phone_at - (sent_at + round_trip / 2)))

    def clock_agreed_on(self) -> _PhoneClock | None:
        quick = sorted(check for check in self._answered if check.round_trip <= _LONGEST_CHECK_SECONDS)
        if len(quick) < _FEWEST_CHECKS:
            return None
        fastest = quick[: max(_FEWEST_CHECKS, len(quick) // 5)]
        return _PhoneClock(statistics.median(check.ahead for check in fastest), doubt=fastest[0].round_trip / 2)

    def clock_by_the_fastest(self) -> _PhoneClock | None:
        if not self._answered:
            return None
        fastest = min(self._answered)
        return _PhoneClock(fastest.ahead, doubt=fastest.round_trip / 2)


class _MatchedPhone:
    def __init__(self, audio: Audio, tapped_at: float, *, began_by: float) -> None:
        self.audio = audio
        self.began_by = began_by
        self.line: _Line | None = None
        self.clock: _PhoneClock | None = None
        self.left = False
        self.checks = _TimingChecks()
        self._tapped_at = tapped_at
        self._matches: list[_Match] = []
        self._next_match_end: int | None = None

    @property
    def placed_line(self) -> _Line:
        assert self.line is not None, "only a placed Phone's audio has places and times on the session's clock"
        return self.line

    def rough_line(self) -> _Line | None:
        if self.clock is None:
            return None
        return _Line(-(self._tapped_at - self.clock.ahead) * RATE, RATE)

    def behind(self, at: float) -> float:
        return at - (self.line or self._line_by_arrival()).time(self.audio.end)

    def keeps_up(self, at: float) -> bool:
        return not self.left and self.behind(at) <= _KEEPS_UP_SECONDS

    def heard(self, at: float) -> None:
        self.began_by = min(self.began_by, at - self.audio.end / RATE)

    def follow_clock(self, clock: _PhoneClock) -> None:
        self.clock = clock

    def settle_its_line(self) -> None:
        self.line = self.line or self.rough_line() or self._line_by_arrival()

    def leave(self) -> None:
        self.left = True

    def unsure_by(self) -> float:
        return self.clock.doubt if self.clock is not None and not self._matches else 0.0

    def stretch_to_match(self) -> range | None:
        length = round((_LATER_WINDOW_SECONDS if self._matches else _FIRST_WINDOW_SECONDS) * RATE)
        if self._next_match_end is None or self._next_match_end - length < self.audio.first:
            self._next_match_end = self.audio.first + length
        end = self._next_match_end
        return range(end - length, end) if self.audio.end >= end else None

    def match_later(self, end: int) -> None:
        self._next_match_end = end + round((_LATER_EVERY_SECONDS if self._matches else _FIRST_EVERY_SECONDS) * RATE)

    def match(self, match: _Match) -> None:
        self._matches.append(match)
        self.line = _fitted(self._matches, self.line)

    def _line_by_arrival(self) -> _Line:
        return _Line(-self.began_by * RATE, RATE)


class ClockMatch:
    def __init__(self) -> None:
        self._phones: dict[str, _MatchedPhone] = {}
        self._reference: _MatchedPhone | None = None
        self._checks_sent = 0

    def tapped(self, phone: str, audio: Audio, at: float, *, tapped_at: float) -> None:
        self._phones[phone] = _MatchedPhone(audio, tapped_at, began_by=at)
        self._keep_a_reference(at)

    def heard(self, phone: str, at: float) -> None:
        matched = self._phones[phone]
        matched.heard(at)
        self._keep_a_reference(at)
        for other in self._phones.values():
            self._match(other)
        if at - matched.began_by >= _UNMATCHED_SECONDS:
            self._place(matched)

    def timing_check(self, phone: str, at: float) -> int | None:
        matched = self._phones[phone]
        if matched.line is not None or not matched.checks.due(at):
            return None
        self._checks_sent += 1
        matched.checks.send(self._checks_sent, at)
        return self._checks_sent

    def answered(self, phone: str, number: int, phone_at: float, *, at: float) -> None:
        matched = self._phones[phone]
        matched.checks.answer(number, phone_at, at=at)
        if matched.line is None and (clock := matched.checks.clock_agreed_on()) is not None:
            matched.follow_clock(clock)
            self._match(matched)

    def left(self, phone: str, at: float) -> None:
        matched = self._phones[phone]
        self._place(matched)
        matched.leave()
        self._keep_a_reference(at)

    def placed(self, phone: str) -> bool:
        return self._phones[phone].line is not None

    def place(self, phone: str, at: float) -> int:
        return round(self._phones[phone].placed_line.place(at))

    def time(self, phone: str, place: float) -> float:
        return self._phones[phone].placed_line.time(place)

    def keeps_up(self, phone: str, at: float) -> bool:
        return self._phones[phone].keeps_up(at)

    def _keep_a_reference(self, at: float) -> None:
        if self._reference is not None and self._reference.keeps_up(at):
            return
        others = [matched for matched in self._phones.values() if matched.keeps_up(at)]
        if placed := [matched for matched in others if matched.line is not None]:
            self._reference = min(placed, key=lambda matched: matched.behind(at))
        elif others:
            self._place(others[0])
            self._reference = others[0]

    def _place(self, matched: _MatchedPhone) -> None:
        if matched.line is None and matched.clock is None and (clock := matched.checks.clock_by_the_fastest()):
            matched.follow_clock(clock)
            if self._reference is not None:
                self._match(matched)
        matched.settle_its_line()

    def _known_reference(self) -> _MatchedPhone:
        assert self._reference is not None, "the first Phone to tap is the reference"
        return self._reference

    def _match(self, matched: _MatchedPhone) -> None:
        reference = self._known_reference()
        known = reference.placed_line
        if matched is reference or matched.left:
            return
        while (line := matched.line or matched.rough_line()) is not None:
            if (stretch := matched.stretch_to_match()) is None:
                return
            search = _SEARCH_SECONDS + matched.unsure_by()
            start_at, end_at = line.time(stretch.start), line.time(stretch.stop)
            sought = range(round(known.place(start_at - search)), round(known.place(end_at + search)))
            if reference.audio.end < sought.stop and not reference.left:
                return
            if reference.audio.first <= sought.start and sought.stop <= reference.audio.end:
                self._match_stretch(matched, line, start_at, end_at=end_at, sought=sought)
            matched.match_later(stretch.stop)

    def _match_stretch(
        self, matched: _MatchedPhone, line: _Line, start_at: float, *, end_at: float, sought: range
    ) -> None:
        reference = self._known_reference()
        known = reference.placed_line
        start = round(known.place(start_at))
        places = torch.arange(start, round(known.place(end_at)), dtype=torch.float64)
        times = (places - known.start) / known.pace
        sound = matched.audio.at(line.start + line.pace * times)
        found = _found_in(reference.audio.between(sought.start, end=sought.stop), sound=sound)
        if found is None:
            return
        middle_at = (start_at + end_at) / 2
        late_by = known.time(sought.start + found) - known.time(start)
        matched.match(_Match(line.place(middle_at), middle_at + late_by))


def _found_in(heard: torch.Tensor, *, sound: torch.Tensor) -> int | None:
    size = 1 << (len(heard) + len(sound)).bit_length()
    frequencies = torch.fft.rfftfreq(size, 1 / RATE)
    cross = torch.fft.rfft(sound, size).conj() * torch.fft.rfft(heard, size)
    in_band = (frequencies >= _SPEECH_BAND[0]) & (frequencies <= _SPEECH_BAND[1])
    weighted = torch.where(in_band, cross / (cross.abs() + 1e-12), 0)
    correlation = torch.fft.irfft(weighted, size)[: len(heard) - len(sound) + 1]
    peak = int(correlation.argmax())
    rest = torch.cat([correlation[: max(0, peak - _PEAK_HALF_WIDTH)], correlation[peak + _PEAK_HALF_WIDTH + 1 :]])
    stands_out = bool(correlation[peak] - rest.mean() > _PEAK_DEVIATIONS * rest.std())
    return peak if stands_out else None


def _fitted(matches: Sequence[_Match], last: _Line | None) -> _Line:
    pace = RATE if last is None else last.pace
    times = [match.at for match in matches]
    if max(times) - min(times) < _DRIFT_SPAN_SECONDS:
        return _Line(statistics.median(match.place - pace * match.at for match in matches), pace)
    line = _line_through(matches)
    for _ in range(_TIMES_REFITTED):
        on_the_line = [match for match in matches if abs(line.time(match.place) - match.at) <= _OFF_THE_LINE_SECONDS]
        line = _line_through(on_the_line if len(on_the_line) >= _FEWEST_ON_A_LINE else matches)
    return line


def _line_through(matches: Sequence[_Match]) -> _Line:
    pace, start = statistics.linear_regression([match.at for match in matches], [match.place for match in matches])
    return _Line(start, pace)
