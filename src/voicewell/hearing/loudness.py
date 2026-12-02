"""Loudness, a part of Hearing with an interface of its own: how loud each Phone's audio is, measured as its levels
at each beat, and judged by how far it rises above the Phone's Background noise level, in one place."""

import bisect
import itertools
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

import torch

from voicewell.hearing.listener import RATE

# How long each of a Phone's levels is measured over, in samples at RATE: 20 ms. An unmeasured starting value.
LEVEL_SAMPLES = round(0.02 * RATE)
# The power given to silence, -100 dB below full scale, so that every level has a decibel value.
SILENCE_POWER = 1e-10
# A Phone's Background noise level is this share of the way up its levels over the last BACKGROUND_SECONDS: untuned
# starting values (docs/research/picking-settings.md: the 10th percentile over 120 s).
BACKGROUND_SHARE = 0.1
BACKGROUND_SECONDS = 120.0


@dataclass(frozen=True)
class Levels:
    """How loud Phone `phone`'s audio was from `start` to `end` on the session's clock, in seconds from the session's
    start, measured over short stretches one after another spread evenly from `start` to `end`. Made by `measured`,
    and read only by a Phone's Loudness."""

    phone: int
    start: float
    end: float
    powers: tuple[float, ...]

    @staticmethod
    def measured(phone: int, start: float, end: float, samples: torch.Tensor) -> "Levels":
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


@dataclass
class TurnLoudness:
    """How loud one of a Phone's Diarizer turns was, its pieces' levels joined as its Phone's Loudness hears them:
    while its speaker talked alone, and while they talked at all."""

    _alone: "_Mean" = field(default_factory=lambda: _Mean())
    _talking: "_Mean" = field(default_factory=lambda: _Mean())

    def add(self, power: float, alone: bool) -> None:
        """Adds `power`, measured while its speaker talked, and `alone` if nobody else did."""
        self._talking.add(power)
        if alone:
            self._alone.add(power)

    def mean(self) -> "_Mean":
        """Its powers while its speaker talked alone, or while they talked at all if never alone."""
        return self._alone if self._alone.counted else self._talking


class Loudness:
    """One Phone's loudness: its levels as they are added, each Levels following on from the last without gaps or
    overlaps, and its Background noise level over the last BACKGROUND_SECONDS of them. Every rise is in decibels above
    the Background noise level, and -inf where no level was measured."""

    def __init__(self) -> None:
        # Its levels, in the order measured, each with the stretch it was measured over on the session's clock.
        self._levels: list[_Level] = []
        self._background = 0.0

    def add(self, levels: Levels) -> None:
        """Adds `levels`, the Phone's next."""
        length = (levels.end - levels.start) / len(levels.powers)
        self._levels.extend(
            _Level(levels.start + stretch * length, levels.start + (stretch + 1) * length, power)
            for stretch, power in enumerate(levels.powers)
        )
        self._levels = [level for level in self._levels if level.end > levels.end - BACKGROUND_SECONDS]
        # Sorting 120 s of levels at every beat measured 1.3 ms a beat on the Mac (#327): left plain.
        quiet_first = sorted(level.power for level in self._levels)
        self._background = 10 * math.log10(quiet_first[int(BACKGROUND_SHARE * len(quiet_first))])

    def rise_over(self, start: float, end: float) -> float:
        """How far the mean level from `start` to `end` rises."""
        return self._rise(_Mean.of(level.power for level in self._levels_over(start, end)))

    def hear_turn(self, turn: TurnLoudness, start: float, end: float, others: Sequence[tuple[float, float]]) -> None:
        """Adds to `turn` the levels added so far from `start` to `end`, a piece of it, each counted as alone where
        none of the other speakers' turns, `others`, each from its start to its end, overlaps it."""
        for level in self._levels_over(start, end):
            alone = not any(other_start < level.end and level.start < other_end for other_start, other_end in others)
            turn.add(level.power, alone)

    def rise(self, turn: TurnLoudness) -> float:
        """How far `turn` rises: its mean level while its speaker talks alone, or while they talk at all if never
        alone."""
        return self._rise(turn.mean())

    def _rise(self, mean: "_Mean") -> float:
        if not mean.counted:
            return -math.inf
        return 10 * math.log10(mean.summed / mean.counted) - self._background

    def _levels_over(self, start: float, end: float) -> list["_Level"]:
        """The levels measured over stretches partly within `start` to `end`."""
        first = bisect.bisect_right(self._levels, start, key=lambda level: level.end)
        return list(itertools.takewhile(lambda level: level.start < end, self._levels[first:]))


@dataclass
class _Mean:
    """Powers, not in decibels, summed with how many were summed."""

    summed: float = 0.0
    counted: int = 0

    def add(self, power: float) -> None:
        self.summed += power
        self.counted += 1

    @staticmethod
    def of(powers: Iterable[float]) -> "_Mean":
        mean = _Mean()
        for power in powers:
            mean.add(power)
        return mean


class _Level(NamedTuple):
    """A Phone's power, not in decibels, over the stretch from `start` to `end` on the session's clock."""

    start: float
    end: float
    power: float
