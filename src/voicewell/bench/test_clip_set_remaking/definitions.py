"""What a Test clip set is composed from: each Source meeting's people, as their own headsets heard them, and their
turns."""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from voicewell.bench.replaying.test_clip_set import Span, Word

# The rate of a Source meeting's speech, as AMI's headsets recorded it, in samples a second.
SOURCE_RATE = 16_000


@dataclass(frozen=True)
class Turn:
    """One stretch of one person's speech, cut where the meeting's human transcript cuts it, in seconds of the meeting.
    Every word in it is timed and lies within it."""

    start_s: float
    end_s: float
    words: tuple[Word, ...]

    @property
    def seconds(self) -> float:
        """How long the turn lasts, in seconds."""
        return self.end_s - self.start_s


@dataclass(frozen=True)
class SourcePerson:
    """One person as heard by their own headset in one Source meeting (ADR 140).

    `person` names them across meetings, so one person is never seated twice at a table. `laughs` are the stretches,
    in seconds of the meeting, where they laugh without words. `speech(from_s, to_s)` is their headset's audio between
    two moments of the meeting, at SOURCE_RATE, as floats between -1 and 1.
    """

    person: str
    meeting: str
    turns: tuple[Turn, ...]
    laughs: tuple[Span, ...]
    speech: Callable[[float, float], np.ndarray]
