"""The speaker scorer: asks of two stretches of speech "were these said by the same person?", answered with a chance,
and groups each beat's turns into Voices by it. Fitting, replays and the live app all ask it the same way, so
it is taught exactly what it is asked."""

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

__all__ = [
    "SPEAKER_SCORER_INPUTS",
    "SpeakerScorerNumbers",
    "TurnHeard",
    "VoiceDecisions",
    "VoiceHeard",
    "group",
    "turn_vs_turn",
    "turn_vs_voice",
]

type Vector = npt.NDArray[np.float64]


@dataclass(frozen=True)
class TurnHeard:
    """One Turn as the scorer hears it: the Phone that heard it, by name, when it was said from `start` to
    `end` on the session's clock, its voiceprint scaled to a length of 1, and the Diarizer's chance that someone else
    talks too over it: the mean, over its frames, of the second-likeliest speaker's chance."""

    phone: str
    start: float
    end: float
    voiceprint: Vector
    someone_else: float

    @property
    def seconds(self) -> float:
        return self.end - self.start


@dataclass(frozen=True)
class VoiceHeard:
    """A Voice so far as the scorer hears it: its finished turns' voiceprints, each scaled to a length of 1,
    summed; how many seconds of speech they hold; and when the last ended, on the session's clock."""

    summed: Vector
    seconds: float
    last_end: float


@dataclass(frozen=True)
class SpeakerScorerNumbers:
    """The speaker scorer's Coefficients: a starting point, and a weight for each input it was fitted on, by the input's
    name, in the input's own units."""

    start: float
    weights: Mapping[str, float]

    def chance(self, inputs: Vector) -> float:
        """The chance two stretches, with the scorer's `inputs` for them, in the order of its weights, are one person's."""
        weights = np.array(list(self.weights.values()))
        return 1 / (1 + math.exp(-(self.start + float(inputs @ weights))))


@dataclass(frozen=True)
class VoiceDecisions:
    """The Voice decisions' learned numbers, which group turns into Voices: the speaker scorer's, and the Clustering
    threshold a turn joins the voice likeliest the same person at."""

    speaker_scorer: SpeakerScorerNumbers
    clustering_threshold: float


def turn_vs_voice(turn: TurnHeard, voice: VoiceHeard, inputs: Sequence[str]) -> Vector:
    """The scorer's `inputs`, each named in SPEAKER_SCORER_INPUTS, for whether `turn` was said by `voice`."""
    return np.array([SPEAKER_SCORER_INPUTS[name](turn.voiceprint, voice.summed) for name in inputs])


def turn_vs_turn(one: TurnHeard, other: TurnHeard, inputs: Sequence[str]) -> Vector:
    """The scorer's `inputs`, each named in SPEAKER_SCORER_INPUTS, for whether two turns heard on two Phones at the same
    moment are one person's."""
    return np.array([SPEAKER_SCORER_INPUTS[name](one.voiceprint, other.voiceprint) for name in inputs])


def group(
    turns: Sequence[TurnHeard],
    voices: Mapping[int, tuple[VoiceHeard, Sequence[tuple[str, float, float]]]],
    numbers: SpeakerScorerNumbers,
    threshold: float,
) -> list[tuple[int | None, int, float | None, float | None]]:
    """Groups a beat's `turns` with `voices` so far, at a chance of at least `threshold`, never into two voices or two
    turns one Phone heard at once. Gives each turn its voice or None, its group, and its likeliest chances or None."""
    numbered = list(voices)
    inputs = tuple(numbers.weights)
    links: list[tuple[float, int, int]] = []
    for at, turn in enumerate(turns):
        for place, voice in enumerate(numbered):
            links.append((numbers.chance(turn_vs_voice(turn, voices[voice][0], inputs)), at, len(turns) + place))
        for later_at in range(at + 1, len(turns)):
            later = turns[later_at]
            if later.phone != turn.phone and min(turn.end, later.end) > max(turn.start, later.start):
                links.append((numbers.chance(turn_vs_turn(turn, later, inputs)), at, later_at))
    likeliest: tuple[dict[int, float], dict[int, float]] = ({}, {})
    for chance, one, other in links:
        against = likeliest[0] if other >= len(turns) else likeliest[1]
        for side in (one, other):
            against[side] = max(chance, against.get(side, 0.0))
    root = list(range(len(turns) + len(numbered)))
    members = {side: [side] for side in root}

    def heard(side: int) -> list[tuple[str, float, float]]:
        if side < len(turns):
            return [(turns[side].phone, turns[side].start, turns[side].end)]
        return list(voices[numbered[side - len(turns)]][1])

    for chance, one, other in sorted(links, key=lambda link: -link[0]):
        if chance < threshold:
            break
        mine, theirs = root[one], root[other]
        if mine == theirs or sum(side >= len(turns) for side in members[mine] + members[theirs]) > 1:
            continue
        ours = [stretch for side in members[mine] for stretch in heard(side)]
        clash = any(
            phone == other_phone and min(end, other_end) > max(start, other_start)
            for side in members[theirs]
            for other_phone, other_start, other_end in heard(side)
            for phone, start, end in ours
        )
        if clash:
            continue
        for side in members[theirs]:
            root[side] = mine
        members[mine] += members.pop(theirs)
    return [
        (
            next((numbered[side - len(turns)] for side in members[root[at]] if side >= len(turns)), None),
            root[at],
            likeliest[0].get(at),
            likeliest[1].get(at),
        )
        for at in range(len(turns))
    ]


def _likeness(one: Vector, other: Vector) -> float:
    """How alike two voiceprints point, from -1 to 1; 0 if either is nothing."""
    lengths = float(np.linalg.norm(one) * np.linalg.norm(other))
    return float(one @ other) / lengths if lengths > 1e-9 else 0.0


# Each input the speaker scorer can weigh, by the name a Config gives it: from two stretches' voiceprints, how alike
# they sound.
SPEAKER_SCORER_INPUTS: Mapping[str, Callable[[Vector, Vector], float]] = {"likeness": _likeness}
