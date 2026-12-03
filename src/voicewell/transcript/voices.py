"""Temporary voices, a part of the Transcript with an interface of its own: who a turn's Voiceprint sounds like, how
alike two voices are, how a voice's turns are pooled, when two voices are joined, and the Same-voice line and the
Joining line, in one place (ADR 121)."""

import math
from collections.abc import Sequence

from voicewell.hearing import Voiceprint

# A Voiceprint sounds like a voice whose pooled Voiceprint is at least this like it, as a likeness from -1 to 1, higher
# the likelier both are one person's. A starting value, to be tuned: the likeness at which 1 in 500 comparisons of a
# stretch with someone else's 5 s voice sample passes (docs/research/voiceprint-models-on-test-clips.md); here a turn
# is compared with a voice's pooled turns.
SAME_VOICE_LINE = 0.38
# Two voices are joined into one once their pooled Voiceprints are at least this alike: clearly alike, by a line
# stricter than the Same-voice line, since joining changes the voice of Saved lines already shown. Tuned on the Tuning
# clip set against the headline, voice changes and short-reply credit: the starting value, kept (ADR 121, #429).
JOINING_LINE = 0.42


class TemporaryVoices:
    """The Temporary voices credited so far, each numbered from 1 in the order made, with its turns' Voiceprints pooled,
    each counting as much as any other however loud, so a voice's grows steadier the more its person talks; until it
    is joined into another; two voices are joined once their pooled Voiceprints are at least `joining_line` alike,
    in a session the Joining line, JOINING_LINE."""

    def __init__(self, joining_line: float) -> None:
        self._joining_line = joining_line
        # Each voice's pooled Voiceprint: its turns' Voiceprints, each scaled to a length of 1, summed; and how many
        # turns it pooled. A voice joined into another has neither.
        self._pooled: dict[int, tuple[float, ...]] = {}
        self._turns: dict[int, int] = {}
        self._made = 0

    def sounds_like(self, voiceprint: Voiceprint) -> int | None:
        """The voice whose pooled Voiceprint is likeliest `voiceprint`, if at least SAME_VOICE_LINE like it; else
        None."""
        likenesses = {voice: _likeness(voiceprint.values, pooled) for voice, pooled in self._pooled.items()}
        likeliest = max(likenesses, key=lambda voice: likenesses[voice], default=None)
        return likeliest if likeliest is not None and _one_persons(likenesses[likeliest]) else None

    def credit(self, voiceprint: Voiceprint) -> int:
        """The voice a turn sounding like `voiceprint` is credited to, the one it sounds like or else a new one, its
        voiceprint pooled into the voice's."""
        voice = self.sounds_like(voiceprint)
        if voice is None:
            self._made += 1
            voice = self._made
            self._pooled[voice] = (0.0,) * len(voiceprint.values)
            self._turns[voice] = 0
        length = math.sqrt(sum(value * value for value in voiceprint.values))
        self._pooled[voice] = tuple(
            mine + value / length for mine, value in zip(self._pooled[voice], voiceprint.values, strict=True)
        )
        self._turns[voice] += 1
        return voice

    def join(self) -> list[tuple[int, int]]:
        """Joins every two voices whose pooled Voiceprints are at least its Joining line alike, the likeliest two first,
        and gives each join as the voice joined and the voice it was joined into, in the order joined. Of two voices,
        the one pooled from fewer turns is joined into the other, or of two pooled from as many, the later made into
        the earlier, so the fewest lines change voice. A joined voice's turns are pooled into the other's, and it is
        credited no more."""
        joins: list[tuple[int, int]] = []
        while True:
            pairs = [
                (_likeness(self._pooled[one], self._pooled[other]), one, other)
                for one in self._pooled
                for other in self._pooled
                if one < other
            ]
            likeness, one, other = max(pairs, default=(-math.inf, 0, 0))
            if likeness < self._joining_line:
                return joins
            joined, into = (one, other) if self._turns[one] < self._turns[other] else (other, one)
            self._pooled[into] = tuple(a + b for a, b in zip(self._pooled[into], self._pooled.pop(joined), strict=True))
            self._turns[into] += self._turns.pop(joined)
            joins.append((joined, into))

    @staticmethod
    def new_people[T](turns: Sequence[tuple[T, Voiceprint]]) -> list[T]:
        """Of `turns`, each something of the caller's with its Voiceprint, of turns that sound like no voice, in order,
        those each of a new person's: those not SAME_VOICE_LINE like any before it that is."""
        firsts: list[tuple[float, ...]] = []
        new = []
        for turn, voiceprint in turns:
            if not any(_one_persons(_likeness(voiceprint.values, first)) for first in firsts):
                firsts.append(voiceprint.values)
                new.append(turn)
        return new


def _one_persons(likeness: float) -> bool:
    """Whether two voiceprints this alike are taken for one person's: the one place SAME_VOICE_LINE is applied."""
    return likeness >= SAME_VOICE_LINE


def _likeness(one: Sequence[float], other: Sequence[float]) -> float:
    """How alike two voiceprints' values point, from -1 to 1: 1 for pointing the same way."""
    dot = sum(a * b for a, b in zip(one, other, strict=True))
    return dot / math.sqrt(sum(a * a for a in one) * sum(b * b for b in other))
