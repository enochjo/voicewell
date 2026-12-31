import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from itertools import chain
from pathlib import Path

from voicewell.own_machine.main import Outside, assembled
from voicewell.own_machine.network.fake import FakeNetwork
from voicewell.own_machine.reached import OnTheWifi
from voicewell.session.listener.fake import FakeListener
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.translator import NoTranslator

_CELL = re.compile(r"\x1b\[48;5;(\d+);38;5;(\d+)m▄")
_IS_BLACK: Mapping[str, bool] = {"16": True, "231": False}
_QUIET = 4
_FINDER, _TIMING = 9, 6
_BYTES = 0b0100
_MASKS: Sequence[Callable[[int, int], bool]] = (
    lambda row, column: (row + column) % 2 == 0,
    lambda row, _column: row % 2 == 0,
    lambda _row, column: column % 3 == 0,
    lambda row, column: (row + column) % 3 == 0,
    lambda row, column: (row // 2 + column // 3) % 2 == 0,
    lambda row, column: row * column % 2 + row * column % 3 == 0,
    lambda row, column: (row * column % 2 + row * column % 3) % 2 == 0,
    lambda row, column: ((row + column) % 2 + row * column % 3) % 2 == 0,
)

type _Code = Sequence[Sequence[bool]]


def _seen_in(shown: str) -> _Code:
    lines = [cells for line in shown.splitlines() if (cells := _CELL.findall(line))]
    halves = chain.from_iterable(([top for top, _ in line], [bottom for _, bottom in line]) for line in lines)
    whole = [[_IS_BLACK[colour] for colour in row] for row in halves]
    size = len(whole[0])
    around = [*whole[:_QUIET], *whole[size - _QUIET : size], *([*row[:_QUIET], *row[-_QUIET:]] for row in whole[:size])]
    assert not any(chain.from_iterable(around)), "a scanner needs white all around the code"
    return [row[_QUIET:-_QUIET] for row in whole[_QUIET : size - _QUIET]]


def _scanned(code: _Code) -> str:
    bits = _data_in(code)

    def number(length: int) -> int:
        return int("".join(str(int(next(bits))) for _ in range(length)), 2)

    assert number(4) == _BYTES
    return bytes(number(8) for _ in range(number(8))).decode()


def _data_in(code: _Code) -> Iterator[bool]:
    size = len(code)
    masked = _MASKS[sum(place for dark, place in zip(code[8][2:5], (4, 2, 1), strict=True) if dark) ^ 0b101]
    upwards = True
    for right in (*range(size - 1, _TIMING, -2), 5, 3, 1):
        for row in reversed(range(size)) if upwards else range(size):
            for column in (right, right - 1):
                if not _is_a_pattern((row, column), size=size):
                    yield code[row][column] ^ masked(row, column)
        upwards = not upwards


def _is_a_pattern(place: tuple[int, int], *, size: int) -> bool:
    row, column = place
    top, left = row < _FINDER, column < _FINDER
    bottom, right = row >= size - 8, column >= size - 8
    aligns = {*place} <= set(range(size - 9, size - 4))
    return (top and left) or (top and right) or (bottom and left) or _TIMING in place or aligns


def test_the_qr_code_in_the_terminal_opens_the_host_link(tmp_path: Path) -> None:
    clock = SteppedClock()
    reached = OnTheWifi(tmp_path / "certificates", FakeNetwork("192.168.1.5"), clock, port=8443)
    outside = Outside(FakeListener([]), NoTranslator(), clock, reached, tmp_path, tmp_path)
    machine = assembled(outside, NoTranslator())

    assert _scanned(_seen_in(machine.how_to_reach_it)) == machine.host_link
