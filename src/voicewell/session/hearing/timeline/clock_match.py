import statistics
from dataclasses import dataclass, field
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


@dataclass
class _MatchedPhone:
    audio: Audio
    tapped_at: float
    began_by: float
    line: _Line | None = None
    left: bool = False
    checks_sent: dict[int, float] = field(default_factory=dict)
    last_check_at: float | None = None
    checks: list[tuple[float, float]] = field(default_factory=list)
    clock: _PhoneClock | None = None
    matches: list[tuple[float, float]] = field(default_factory=list)
    next_match_end: int | None = None

    def rough_line(self) -> _Line | None:
        if self.clock is None:
            return None
        return _Line(-(self.tapped_at - self.clock.ahead) * RATE, RATE)

    def line_by_arrival(self) -> _Line:
        return _Line(-self.began_by * RATE, RATE)

    def behind(self, at: float) -> float:
        return at - (self.line or self.line_by_arrival()).time(self.audio.end)

    def keeps_up(self, at: float) -> bool:
        return not self.left and self.behind(at) <= _KEEPS_UP_SECONDS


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
        matched.began_by = min(matched.began_by, at - matched.audio.end / RATE)
        self._keep_a_reference(at)
        for other in self._phones.values():
            self._match(other)
        if at - matched.began_by >= _UNMATCHED_SECONDS:
            self._place(matched)

    def timing_check(self, phone: str, at: float) -> int | None:
        matched = self._phones[phone]
        if matched.line is not None or (
            matched.last_check_at is not None and at - matched.last_check_at < _CHECK_SECONDS
        ):
            return None
        self._checks_sent += 1
        matched.checks_sent[self._checks_sent] = matched.last_check_at = at
        return self._checks_sent

    def answered(self, phone: str, number: int, phone_at: float, *, at: float) -> None:
        matched = self._phones[phone]
        sent_at = matched.checks_sent.pop(number)
        round_trip = at - sent_at
        matched.checks.append((round_trip, phone_at - (sent_at + round_trip / 2)))
        quick = sorted(check for check in matched.checks if check[0] <= _LONGEST_CHECK_SECONDS)
        if matched.line is None and len(quick) >= _FEWEST_CHECKS:
            fastest = quick[: max(_FEWEST_CHECKS, len(quick) // 5)]
            matched.clock = _PhoneClock(statistics.median(ahead for _, ahead in fastest), doubt=fastest[0][0] / 2)
            self._match(matched)

    def left(self, phone: str, at: float) -> None:
        self._place(self._phones[phone])
        self._phones[phone].left = True
        self._keep_a_reference(at)

    def placed(self, phone: str) -> bool:
        return self._phones[phone].line is not None

    def place(self, phone: str, at: float) -> int:
        line = self._phones[phone].line
        assert line is not None, "only a placed Phone's audio has places on the session's clock"
        return round(line.place(at))

    def time(self, phone: str, place: float) -> float:
        line = self._phones[phone].line
        assert line is not None, "only a placed Phone's audio has a time on the session's clock"
        return line.time(place)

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
        if matched.line is None and matched.clock is None and matched.checks:
            round_trip, ahead = min(matched.checks)
            matched.clock = _PhoneClock(ahead, doubt=round_trip / 2)
            if self._reference is not None:
                self._match(matched)
        matched.line = matched.line or matched.rough_line() or matched.line_by_arrival()

    def _placed_reference(self) -> tuple[_MatchedPhone, _Line]:
        assert self._reference is not None, "the first Phone to tap is the reference"
        assert self._reference.line is not None, "a reference is placed as it is chosen"
        return self._reference, self._reference.line

    def _match(self, matched: _MatchedPhone) -> None:
        reference, known = self._placed_reference()
        if matched is reference or matched.left:
            return
        while True:
            line = matched.line or matched.rough_line()
            if line is None:
                return
            first_match = not matched.matches
            window_seconds = _FIRST_WINDOW_SECONDS if first_match else _LATER_WINDOW_SECONDS
            window = round(window_seconds * RATE)
            if matched.next_match_end is None or matched.next_match_end - window < matched.audio.first:
                matched.next_match_end = matched.audio.first + window
            end = matched.next_match_end
            if matched.audio.end < end:
                return
            search = _SEARCH_SECONDS + (matched.clock.doubt if first_match and matched.clock is not None else 0.0)
            start_at, end_at = line.time(end - window), line.time(end)
            sought = range(round(known.place(start_at - search)), round(known.place(end_at + search)))
            if reference.audio.end < sought.stop and not reference.left:
                return
            if reference.audio.first <= sought.start and sought.stop <= reference.audio.end:
                self._match_window(matched, line, start_at, end_at=end_at, sought=sought)
            every = _FIRST_EVERY_SECONDS if not matched.matches else _LATER_EVERY_SECONDS
            matched.next_match_end = end + round(every * RATE)

    def _match_window(
        self, matched: _MatchedPhone, line: _Line, start_at: float, *, end_at: float, sought: range
    ) -> None:
        reference, known = self._placed_reference()
        heard = reference.audio.between(sought.start, end=sought.stop)
        start = round(known.place(start_at))
        places = torch.arange(start, round(known.place(end_at)), dtype=torch.float64)
        times = (places - known.start) / known.pace
        window = matched.audio.at(line.start + line.pace * times)
        size = 1 << (len(heard) + len(window)).bit_length()
        frequencies = torch.fft.rfftfreq(size, 1 / RATE)
        cross = torch.fft.rfft(window, size).conj() * torch.fft.rfft(heard, size)
        in_band = (frequencies >= _SPEECH_BAND[0]) & (frequencies <= _SPEECH_BAND[1])
        weighted = torch.where(in_band, cross / (cross.abs() + 1e-12), 0)
        correlation = torch.fft.irfft(weighted, size)[: len(heard) - len(window) + 1]
        peak = int(correlation.argmax())
        rest = torch.cat([correlation[: max(0, peak - _PEAK_HALF_WIDTH)], correlation[peak + _PEAK_HALF_WIDTH + 1 :]])
        if not correlation[peak] - rest.mean() > _PEAK_DEVIATIONS * rest.std():
            return
        middle_at = (start_at + end_at) / 2
        late_by = known.time(sought.start + peak) - known.time(start)
        matched.matches.append((line.place(middle_at), middle_at + late_by))
        matched.line = _fitted(matched.matches, matched.line)


def _fitted(matches: list[tuple[float, float]], last: _Line | None) -> _Line:
    pace = RATE if last is None else last.pace
    times = [at for _, at in matches]
    if max(times) - min(times) < _DRIFT_SPAN_SECONDS:
        return _Line(statistics.median(place - pace * at for place, at in matches), pace)
    line = _line_through(matches)
    for _ in range(2):
        on_the_line = [(place, at) for place, at in matches if abs(line.time(place) - at) <= _OFF_THE_LINE_SECONDS]
        line = _line_through(on_the_line if len(on_the_line) >= 2 else matches)
    return line


def _line_through(matches: list[tuple[float, float]]) -> _Line:
    pace, start = statistics.linear_regression([at for _, at in matches], [place for place, _ in matches])
    return _Line(start, pace)
