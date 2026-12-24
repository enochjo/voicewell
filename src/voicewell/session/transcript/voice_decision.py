"""The Voice decision: for one Local speaker, the chance it is each Voice already known, the Group's Enrolled voices
among them, and the chance it is someone new, from exactly two inputs per Voice: how alike their pooled voiceprints
sound, and how much speech the one holding less of the two holds. Fitting, replays and the live app all ask it the same
way, so it is taught exactly what it is asked."""

import bisect
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import numpy.typing as npt

__all__ = ["Heard", "Pooled", "VoiceDecisionNumbers", "at_once", "inputs_of", "to_ask"]

type Vector = npt.NDArray[np.float64]


@dataclass(frozen=True)
class Pooled:
    """Speech pooled, a Local speaker's or a Voice's: each stretch's voiceprint, scaled to a length of 1, times its
    seconds, summed; and how many seconds of speech it holds."""

    summed: Vector
    seconds: float

    @staticmethod
    def together(parts: Iterable["Pooled"]) -> "Pooled":
        """`parts`, at least one, pooled into one."""
        held = list(parts)
        return Pooled(np.sum([part.summed for part in held], axis=0), sum(part.seconds for part in held))


class Heard(Protocol):
    """A Local speaker as the Voice decision tells when it was heard: its Phone, by name, and each of its Turns' start
    and end on the session's clock, in order, none overlapping another."""

    @property
    def phone(self) -> str: ...

    @property
    def stretches(self) -> Sequence[tuple[float, float]]: ...


def at_once(one: Heard, other: Heard) -> bool:
    """Whether `one` and `other` were heard on one Phone at the same moment, so are never one Voice."""
    if one.phone != other.phone:
        return False
    for start, end in one.stretches:
        # Of the Turns beginning before `end`, the last ends last. Looked up, as two hours' Turns each compared with
        # every other took longer than a beat.
        begun = bisect.bisect_left(other.stretches, (end,))
        if begun and other.stretches[begun - 1][1] > start:
            return True
    return False


def to_ask[Local](pooled: Mapping[Local, Pooled], asked: dict[Local, float]) -> list[Local]:
    """Of the Local speakers `pooled` at one beat, those the Voice decision is asked of, in the order asked: each whose
    speech changed since last asked, by `asked`, which this keeps, more speech first."""
    changed = sorted(
        (local for local, each in pooled.items() if asked.get(local) != each.seconds),
        key=lambda local: -pooled[local].seconds,
    )
    for local in changed:
        asked[local] = pooled[local].seconds
    return changed


@dataclass(frozen=True)
class VoiceDecisionNumbers:
    """The Voice decision's Coefficients: the weight of "someone new", and the weight of each of a Voice's two inputs,
    in the inputs' own units. A Voice's weight is its inputs weighed; each answer's chance is its weight's share, as a
    softmax gives it."""

    someone_new: float
    likeness: float
    speech: float

    def chances(self, local: Pooled, voices: Sequence[Pooled]) -> tuple[float, list[float]]:
        """The chance `local` is someone new, and the chance it is each of `voices`, in order; they sum to 1."""
        weights = [self.someone_new] + [
            self.likeness * alike + self.speech * speech for alike, speech in (inputs_of(local, v) for v in voices)
        ]
        top = max(weights)
        shares = [math.exp(weight - top) for weight in weights]
        whole = sum(shares)
        return shares[0] / whole, [share / whole for share in shares[1:]]

    def likeliest(self, local: Pooled, voices: Sequence[Pooled]) -> tuple[int | None, float]:
        """The likeliest answer for `local`: the place of one of `voices`, or None for someone new; and its chance."""
        new, chances = self.chances(local, voices)
        likeliest = max(range(len(chances)), key=lambda at: chances[at], default=None)
        if likeliest is not None and chances[likeliest] > new:
            return likeliest, chances[likeliest]
        return None, new


def inputs_of(local: Pooled, voice: Pooled) -> tuple[float, float]:
    """The Voice decision's two inputs for whether `local` is `voice`: how alike their pooled voiceprints point, from -1
    to 1, and the natural log of the seconds of speech the one holding less holds."""
    lengths = float(np.linalg.norm(local.summed) * np.linalg.norm(voice.summed))
    alike = float(local.summed @ voice.summed) / lengths if lengths > 1e-9 else 0.0
    return alike, math.log(max(min(local.seconds, voice.seconds), 1e-3))
