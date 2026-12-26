import bisect
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import numpy.typing as npt

__all__ = ["Heard", "LastAsked", "Pooled", "Vector", "VoiceDecisionNumbers", "at_once", "inputs_of", "likeness"]

type Vector = npt.NDArray[np.float64]


@dataclass(frozen=True)
class Pooled:
    summed: Vector
    seconds: float

    @staticmethod
    def together(parts: Iterable["Pooled"]) -> "Pooled":
        held = list(parts)
        return Pooled(np.sum([part.summed for part in held], axis=0), sum(part.seconds for part in held))


class Heard(Protocol):
    @property
    def phone(self) -> str: ...

    @property
    def stretches(self) -> Sequence[tuple[float, float]]: ...


def at_once(one: Heard, other: Heard) -> bool:
    if one.phone != other.phone:
        return False
    for start, end in one.stretches:
        begun = bisect.bisect_left(other.stretches, (end,))
        if begun and other.stretches[begun - 1][1] > start:
            return True
    return False


class LastAsked[Local]:
    def __init__(self) -> None:
        self._seconds: dict[Local, float] = {}

    def ask_changed(self, pooled: Mapping[Local, Pooled]) -> list[Local]:
        changed = [local for local, each in pooled.items() if self._seconds.get(local) != each.seconds]
        self._seconds.update({local: pooled[local].seconds for local in changed})
        return sorted(changed, key=lambda local: -pooled[local].seconds)


@dataclass(frozen=True)
class VoiceDecisionNumbers:
    someone_new: float
    likeness: float
    speech: float

    def chances[Voice](self, local: Pooled, voices: Mapping[Voice, Pooled]) -> dict[Voice | None, float]:
        weights = {
            answer: self.someone_new * new + self.likeness * alike + self.speech * speech
            for answer, (new, alike, speech) in inputs_of(local, voices).items()
        }
        top = max(weights.values())
        shares = {answer: math.exp(weight - top) for answer, weight in weights.items()}
        whole = sum(shares.values())
        return {answer: share / whole for answer, share in shares.items()}


def inputs_of[Voice](
    local: Pooled, voices: Mapping[Voice, Pooled]
) -> Mapping[Voice | None, tuple[float, float, float]]:
    return {
        None: (1.0, 0.0, 0.0),
        **{
            voice: (0.0, likeness(local.summed, heard.summed), math.log(min(local.seconds, heard.seconds)))
            for voice, heard in voices.items()
        },
    }


def likeness(one: Vector, other: Vector) -> float:
    return float(one @ other / (np.linalg.norm(one) * np.linalg.norm(other)))
