"""Temporary voices, a part of the Transcript with an interface of its own: who a turn's Voiceprint sounds like, how
alike two voices are, how a voice's turns are pooled, and the Same-voice line, in one place (ADR 121)."""

import math
from collections.abc import Sequence

from voicewell.hearing import Voiceprint

# A Voiceprint sounds like a voice whose pooled Voiceprint is at least this like it, as a likeness from -1 to 1, higher
# the likelier both are one person's. A starting value, to be tuned: the likeness at which 1 in 500 comparisons of a
# stretch with someone else's 5 s voice sample passes (docs/research/voiceprint-models-on-test-clips.md); here a turn
# is compared with a voice's pooled turns.
SAME_VOICE_LINE = 0.38


class TemporaryVoices:
    """The Temporary voices credited so far, each numbered from 1 in the order made, with its turns' Voiceprints pooled,
    each counting as much as any other however loud, so a voice's grows steadier the more its person talks."""

    def __init__(self) -> None:
        # Each voice's pooled Voiceprint: its turns' Voiceprints, each scaled to a length of 1, summed.
        self._pooled: dict[int, tuple[float, ...]] = {}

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
            voice = len(self._pooled) + 1
            self._pooled[voice] = (0.0,) * len(voiceprint.values)
        length = math.sqrt(sum(value * value for value in voiceprint.values))
        self._pooled[voice] = tuple(
            mine + value / length for mine, value in zip(self._pooled[voice], voiceprint.values, strict=True)
        )
        return voice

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
