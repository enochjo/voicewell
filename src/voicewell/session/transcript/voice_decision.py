import bisect
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import numpy.typing as npt

__all__ = ["Heard", "Pooled", "Vector", "VoiceDecisionNumbers", "at_once", "inputs_of", "to_ask"]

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


def to_ask[Local](pooled: Mapping[Local, Pooled], asked: dict[Local, float]) -> list[Local]:
    changed = sorted(
        (local for local, each in pooled.items() if asked.get(local) != each.seconds),
        key=lambda local: -pooled[local].seconds,
    )
    for local in changed:
        asked[local] = pooled[local].seconds
    return changed


@dataclass(frozen=True)
class VoiceDecisionNumbers:
    someone_new: float
    likeness: float
    speech: float

    def chances(self, local: Pooled, voices: Sequence[Pooled]) -> tuple[float, list[float]]:
        weights = [self.someone_new] + [
            self.likeness * alike + self.speech * speech for alike, speech in (inputs_of(local, v) for v in voices)
        ]
        top = max(weights)
        shares = [math.exp(weight - top) for weight in weights]
        whole = sum(shares)
        return shares[0] / whole, [share / whole for share in shares[1:]]

    def likeliest(self, local: Pooled, voices: Sequence[Pooled]) -> tuple[int | None, float]:
        new, chances = self.chances(local, voices)
        likeliest = max(range(len(chances)), key=lambda at: chances[at], default=None)
        if likeliest is not None and chances[likeliest] > new:
            return likeliest, chances[likeliest]
        return None, new


def inputs_of(local: Pooled, voice: Pooled) -> tuple[float, float]:
    lengths = float(np.linalg.norm(local.summed) * np.linalg.norm(voice.summed))
    alike = float(local.summed @ voice.summed) / lengths if lengths > 1e-9 else 0.0
    return alike, math.log(max(min(local.seconds, voice.seconds), 1e-3))
