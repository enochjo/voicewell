import math
from dataclasses import dataclass

WINDOW_SECONDS = 4.0
TIMES_HEARD = 2
_SPACING_SECONDS = WINDOW_SECONDS / TIMES_HEARD


@dataclass(frozen=True, order=True)
class Beat:
    number: int

    @staticmethod
    def first_from(seconds: float) -> "Beat":
        return Beat(max(1, math.ceil(seconds / _SPACING_SECONDS)))

    @property
    def at(self) -> float:
        return self.number * _SPACING_SECONDS

    @property
    def middle_to(self) -> float:
        return self.at - (WINDOW_SECONDS - _SPACING_SECONDS) / 2

    @property
    def heard_to(self) -> float:
        return self.at + _SPACING_SECONDS - WINDOW_SECONDS

    def next(self) -> "Beat":
        return Beat(self.number + 1)
