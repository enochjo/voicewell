from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from voicewell.bench._shared.test_clip_set.definitions import Span, Word

# Samples a second.
SOURCE_RATE = 16_000


@dataclass(frozen=True)
class Turn:
    """In seconds of the meeting; every word in it is timed and lies within it."""

    start_s: float
    end_s: float
    words: tuple[Word, ...]

    @property
    def seconds(self) -> float:
        return self.end_s - self.start_s


@dataclass(frozen=True)
class SourcePerson:
    """One person as heard by their own headset in one Source meeting (ADR 140).

    `person` names them across meetings, so one person is never seated twice at a table. `speech(from_s, to_s)` is
    their headset's audio between two moments of the meeting, at SOURCE_RATE, as floats between -1 and 1.
    """

    person: str
    meeting: str
    turns: tuple[Turn, ...]
    laughs: tuple[Span, ...]
    speech: Callable[[float, float], np.ndarray]
