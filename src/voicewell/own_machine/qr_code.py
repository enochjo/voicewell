from itertools import batched

import segno

__all__ = ["drawn"]

_LIGHT, _DARK = 231, 16


def drawn(link: str) -> str:
    rows = [*segno.make(link).matrix_iter()]
    lines = [zip(upper, lower, strict=True) for upper, lower in batched([*rows, bytes(len(rows))], 2)]
    return "\n".join("".join(_cell(upper, below=lower) for upper, lower in line) + "\033[0m" for line in lines)


def _cell(upper: int, *, below: int) -> str:
    return f"\033[48;5;{_colour(upper)};38;5;{_colour(below)}m▄"


def _colour(module: int) -> int:
    return _DARK if module else _LIGHT
