"""Fitting the Voice decisions: Clips' training examples in, the speaker scorer's numbers out. It knows nothing of files,
the Mac or the Home shelf, so the Diarization benchmark's Cross-validation and scripts/fit-scorers fit alike. The
scorer is asked here exactly as the app asks it, by the speaker scorer's own inputs, of Voices pooled as the app pools."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from voicewell.benchmark.clips import Turn
from voicewell.benchmark.stopped import Stopped
from voicewell.played_table import TurnAsked
from voicewell.transcript import VoiceDecisions
from voicewell.transcript.learned_numbers import CLUSTERING_THRESHOLD
from voicewell.transcript.speaker_scorer import SpeakerScorerNumbers, TurnHeard, turn_vs_turn, turn_vs_voice
from voicewell.transcript.voices import PooledVoice

# How hard each input's weight, per spread of the input, is pulled toward 0, so a scorer fitted on Clips that tell
# people apart perfectly still has a weight (prototype #702).
RIDGE = 1.0
# The most rounds a fit takes, and the largest step, in scaled units, of a fit settled: guessed, not measured, as a fit
# settles in a handful of rounds and a smaller step moves no number rounded to 4 places.
_MOST_ROUNDS = 50
_SETTLED = 1e-10
# Added to each weight's curvature only so it can always be solved, too small to move a fit. Guessed.
_SOLVABLE = 1e-9

type _Vector = npt.NDArray[np.float64]


@dataclass(frozen=True)
class TurnExample:
    """A Turn as one beat left it: the beat, counted from 0 in the order Who said it asked; the Turn, numbered the same
    at every beat; the Turn as the speaker scorer hears it; and who really said it, the Speaker who said most of it by
    the Reference, None for nobody."""

    beat: int
    turn: int
    heard: TurnHeard
    said_by: str | None


@dataclass(frozen=True)
class TrainingExamples:
    """The training examples of the Clip named `clip`: every Turn as each beat left it, in the order asked."""

    clip: str
    turns: tuple[TurnExample, ...]


def examples_of(clip: str, turns_asked: Sequence[Sequence[TurnAsked]], reference: Sequence[Turn]) -> TrainingExamples:
    """The training examples of the Clip named `clip`, from every beat's Turns as the app's replay asked of them,
    `turns_asked`, each said by whoever said most of its words by its Reference, `reference`."""
    return TrainingExamples(
        clip,
        tuple(
            TurnExample(
                beat,
                asked.turn,
                TurnHeard(asked.phone, asked.start, asked.end, np.array(asked.voiceprint), asked.someone_else),
                _said_by(asked.start, asked.end, reference),
            )
            for beat, turns in enumerate(turns_asked)
            for asked in turns
        ),
    )


def fitted(examples: Iterable[TrainingExamples]) -> VoiceDecisions:
    """The Voice decisions fitted on Clips' training examples `examples`, "same person" and "different people" weighed
    equally. Raises Stopped when they hold no comparison of one person, or none of two."""
    inputs: list[_Vector] = []
    same: list[bool] = []
    for clip in examples:
        for compared, one_person in _comparisons(clip.turns):
            inputs.append(compared)
            same.append(one_person)
    labels = np.array(same, dtype=float)
    if labels.size == 0 or labels.min() == labels.max():
        raise Stopped(
            "The Clips hold no two stretches of speech by one person, or none by two people, so the speaker scorer "
            "can't be fitted on them."
        )
    # Each kind weighs half in all, so the scorer leans neither way however many of one kind there are.
    weights = np.where(labels == 1, len(labels) / (2 * labels.sum()), len(labels) / (2 * (len(labels) - labels.sum())))
    start, learned = _fit_logistic(np.array(inputs), labels, weights)
    return VoiceDecisions(
        SpeakerScorerNumbers(round(start, 4), *(round(float(weight), 4) for weight in learned)), CLUSTERING_THRESHOLD
    )


def _comparisons(turns: Sequence[TurnExample]) -> list[tuple[_Vector, bool]]:
    """Every comparison the app makes in one Clip, as the scorer's inputs and whether it is one person: each Turn against
    each Speaker's Turns finished before its beat, pooled as a Voice pools them, and two Phones' Turns at one moment."""
    # A Turn is finished after the beat it was last asked at, so is pooled from the next beat on, as Who said it pools it.
    finishing: dict[int, list[tuple[str, TurnHeard]]] = defaultdict(list)
    for example in {example.turn: example for example in turns}.values():
        if example.said_by is not None:
            finishing[example.beat].append((example.said_by, example.heard))
    at_each_beat: dict[int, list[TurnExample]] = defaultdict(list)
    for one in turns:
        at_each_beat[one.beat].append(one)
    pooled: dict[str, PooledVoice] = {}
    made: list[tuple[_Vector, bool]] = []
    for beat, here in sorted(at_each_beat.items()):
        voices = [(speaker, voice) for speaker, pool in pooled.items() if (voice := pool.heard()) is not None]
        for at, one in enumerate(here):
            for speaker, voice in voices:
                made.append((turn_vs_voice(one.heard, voice), one.said_by == speaker))
            for other in here[at + 1 :]:
                a, b = one.heard, other.heard
                if a.phone != b.phone and min(a.end, b.end) > max(a.start, b.start):
                    made.append((turn_vs_turn(a, b), one.said_by is not None and one.said_by == other.said_by))
        for speaker, heard in finishing[beat]:
            pooled.setdefault(speaker, PooledVoice()).add(heard.phone, heard.voiceprint, heard.start, heard.end)
    return made


def _said_by(start: float, end: float, reference: Sequence[Turn]) -> str | None:
    """The Speaker who said most of the words, by `reference`, from `start` to `end`; None for no word then."""
    said: dict[str, float] = defaultdict(float)
    for turn in reference:
        for word in turn.words:
            overlap = min(end, word.end_s) - max(start, word.start_s)
            if overlap > 0:
                said[turn.speaker] += overlap
    return max(said, key=lambda speaker: said[speaker]) if said else None


def _fit_logistic(inputs: _Vector, labels: _Vector, weights: _Vector) -> tuple[float, _Vector]:
    """The logistic regression of `labels` on `inputs`, each example weighed by `weights`, with RIDGE on each input's
    weight per its spread; its starting point and weights, in the inputs' own units."""
    middle = np.average(inputs, axis=0, weights=weights)
    spread = np.sqrt(np.average((inputs - middle) ** 2, axis=0, weights=weights))
    spread[spread == 0] = 1.0
    scaled = np.hstack([np.ones((len(inputs), 1)), (inputs - middle) / spread])
    ridge = np.full(scaled.shape[1], RIDGE)
    ridge[0] = 0.0
    learned = np.zeros(scaled.shape[1])
    for _ in range(_MOST_ROUNDS):
        chance = 1 / (1 + np.exp(-(scaled @ learned)))
        slope = scaled.T @ (weights * (chance - labels)) + ridge * learned
        curve = (scaled * (weights * chance * (1 - chance))[:, None]).T @ scaled + np.diag(ridge + _SOLVABLE)
        step = np.linalg.solve(curve, slope)
        learned -= step
        if np.abs(step).max() < _SETTLED:
            break
    raw = learned[1:] / spread
    return float(learned[0] - raw @ middle), raw
