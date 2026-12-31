import re
from itertools import chain

import segno

from voicewell.own_machine.qr_code import drawn

_LINK = "https://192.168.1.5:8443/#host=kept-between-us"
_CELL = re.compile(r"\x1b\[48;5;(\d+);38;5;(\d+)m▄")
_BLACK, _WHITE = "16", "231"


def test_it_is_black_on_white_in_any_terminal_with_backgrounds_filling_the_gaps_between_lines() -> None:
    cells = [_CELL.findall(line) for line in drawn(_LINK).splitlines()]
    shown = [*chain.from_iterable(([top for top, _ in line], [bottom for _, bottom in line]) for line in cells)]

    code = [[_BLACK if dark else _WHITE for dark in row] for row in segno.make(_LINK).matrix_iter()]
    assert shown[: len(code)] == code
