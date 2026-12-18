"""Local speakers: each person the Diarizer tells apart on one Phone, for its whole Recording, with all their speech
pooled, whether or not a word was shown in it, so Who said it never hangs on the word scorer's choices."""

from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

from voicewell.hearing import SHORTEST_VOICEPRINT_SECONDS
from voicewell.transcript.turns import Turn
from voicewell.transcript.voice_decision import Pooled

type _Vector = npt.NDArray[np.float64]


@dataclass(eq=False)
class LocalSpeaker:
    """One Local speaker: its Phone, by name, and its Diarizer speaker there; the Voice it joined, None until decided;
    its speech so far, each Turn pooled once as its latest part left it, weighed by its length, at least the shortest
    voiceprint's, kept after its Phone forgets the Turn; and, if `watched`, each ended Turn's alone, for drift."""

    phone: str
    speaker: int
    watched: bool = False
    voice: int | None = None
    # Every Turn's start and end on the session's clock, in order, the latest still growing.
    stretches: list[tuple[float, float]] = field(default_factory=list)
    _folded: _Vector | None = None
    _folded_seconds: float = 0.0
    _latest: Turn | None = None
    # If watched, each Turn ended, one another of its Turns followed: its start, end, and speech pooled alone.
    _ended: list[tuple[float, float, Pooled]] = field(default_factory=list)
    _ended_asked: int = 0

    def hear(self, turn: Turn) -> None:
        """Hears `turn`, its latest Turn so far, or one following it."""
        if turn is self._latest:
            self.stretches[-1] = (turn.start, turn.end)
            return
        if self._latest is not None:
            alone, seconds = self._with(self._latest, None, 0.0) if self.watched else (None, 0.0)
            if alone is not None:
                self._ended.append((self._latest.start, self._latest.end, Pooled(alone, seconds)))
            self._folded, self._folded_seconds = self._with(self._latest, self._folded, self._folded_seconds)
        self._latest = turn
        self.stretches.append((turn.start, turn.end))

    def pooled(self) -> Pooled | None:
        """Its speech pooled, None before any voiceprint of it is heard."""
        if self._latest is None:
            return None
        summed, seconds = self._with(self._latest, self._folded, self._folded_seconds)
        return None if summed is None or not np.any(summed) else Pooled(summed, seconds)

    def recent(self, seconds: float) -> "Recent | None":
        """If watched and a Turn of it ended since last asked, its Turns ended within `seconds` of the latest's end."""
        if len(self._ended) == self._ended_asked:
            return None
        self._ended_asked = len(self._ended)
        since = self._ended[-1][1] - seconds
        recent = [pooled for _, end, pooled in self._ended if end > since]
        before = [pooled for _, end, pooled in self._ended if end <= since]
        start = next(start for start, end, _ in self._ended if end > since)
        return Recent(start, self._ended[-1][1], Pooled.together(recent), Pooled.together(before) if before else None)

    @staticmethod
    def _with(turn: Turn, summed: _Vector | None, seconds: float) -> tuple[_Vector | None, float]:
        """`summed` and `seconds` with `turn` pooled in."""
        values = np.array(turn.voiceprint.values, dtype=np.float64)
        length = float(np.linalg.norm(values))
        if not length:
            return summed, seconds
        held = max(turn.end - turn.start, SHORTEST_VOICEPRINT_SECONDS)
        weighed = values / length * held
        return (weighed if summed is None else summed + weighed), seconds + held


@dataclass(frozen=True)
class Recent:
    """A Local speaker's recent Turns: from when to when they were said, their speech pooled, and its speech before
    them pooled, None with none."""

    start: float
    end: float
    speech: Pooled
    before: Pooled | None
