"""Fitting the Voice decision: Clips' training examples in, its Coefficients out. It knows nothing of files, the Mac
or the Home shelf, so the Diarization benchmark's Cross-validation and scripts/fit-scorers fit alike. The decision is
asked here exactly as the app asks it, of each Local speaker as its speech grows, against Voices pooled as the app pools
them, each made of the Local speakers of one Speaker by the Reference."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from voicewell.benchmark.clips import Turn
from voicewell.benchmark.stopped import Stopped
from voicewell.played_table import LocalSpeakerAsked
from voicewell.transcript import VoiceDecisionNumbers
from voicewell.transcript.voice_decision import Pooled, at_once, inputs_of, to_ask

# The most rounds a fit takes, and the largest step of a fit settled: guessed, not measured, as a fit settles in a
# handful of rounds and a smaller step moves no number rounded to 4 places.
_MOST_ROUNDS = 100
_SETTLED = 1e-10
# Added to each weight's curvature so it can always be solved, and so Clips that tell people apart perfectly still give
# finite weights: about one example's worth, too little to move a fit that has an answer. Guessed.
_SOLVABLE = 1e-3

type _Vector = npt.NDArray[np.float64]


@dataclass(frozen=True)
class LocalSpeakerExample:
    """A Local speaker as one beat left it: the beat, counted from 0 in the order Who said it heard them; its Phone, by
    name, and its Diarizer speaker there; all its speech pooled so far; when each of its Turns so far was, on the
    session's clock; and who really said it, the Speaker who said most of its speech's words by the Reference over the
    whole Clip, None for nobody."""

    beat: int
    phone: str
    speaker: int
    pooled: Pooled
    stretches: tuple[tuple[float, float], ...]
    said_by: str | None


@dataclass(frozen=True)
class TrainingExamples:
    """The training examples of the Clip named `clip`: every Local speaker as each beat left it, in the order heard."""

    clip: str
    local_speakers: tuple[LocalSpeakerExample, ...]


@dataclass(frozen=True)
class Choice:
    """One Voice decision the app makes, as the Reference answers it: a Local speaker's speech pooled; each Voice it may
    join, pooled; the right one's place among them, None for someone new; and how much it weighs in the fit."""

    local: Pooled
    voices: tuple[Pooled, ...]
    right: int | None
    weight: float


def examples_of(clip: str, asked: Sequence[Sequence[LocalSpeakerAsked]], reference: Sequence[Turn]) -> TrainingExamples:
    """The training examples of the Clip named `clip`, from every beat's Local speakers as the app's replay heard them,
    `asked`, each said by whoever said most of the words in its speech by its Reference, `reference`."""
    stretches: dict[tuple[str, int], dict[float, float]] = defaultdict(dict)
    so_far: list[tuple[int, LocalSpeakerAsked, tuple[tuple[float, float], ...]]] = []
    for beat, local_speakers in enumerate(asked):
        for one in local_speakers:
            heard = stretches[one.phone, one.speaker]
            heard[one.start] = one.end
            so_far.append((beat, one, tuple(sorted(heard.items()))))
    said_by = {local: _said_by(sorted(heard.items()), reference) for local, heard in stretches.items()}
    return TrainingExamples(
        clip,
        tuple(
            LocalSpeakerExample(
                beat,
                one.phone,
                one.speaker,
                Pooled(np.array(one.summed), one.seconds),
                heard,
                said_by[one.phone, one.speaker],
            )
            for beat, one, heard in so_far
        ),
    )


def choices_of(examples: TrainingExamples) -> list[Choice]:
    """Every Voice decision one Clip asks, by its Reference: each Local speaker at each beat its speech grew, against one
    Voice per Speaker of the others decided by then, as the app asks; each Local speaker weighs 1 over its beats."""
    by_beat: dict[int, list[LocalSpeakerExample]] = defaultdict(list)
    for one in examples.local_speakers:
        by_beat[one.beat].append(one)
    # The order the app first decides them in, and each beat it is asked again at, its speech grown.
    decided: dict[tuple[str, int], int] = {}
    first: dict[tuple[str, int], int] = {}
    seconds: dict[tuple[str, int], float] = {}
    asked: list[tuple[int, LocalSpeakerExample]] = []
    for beat, here in sorted(by_beat.items()):
        by_local = {(one.phone, one.speaker): one for one in here}
        for local in to_ask({local: one.pooled for local, one in by_local.items()}, seconds):
            decided.setdefault(local, len(decided))
            first.setdefault(local, beat)
            asked.append((beat, by_local[local]))
    beats_asked: dict[tuple[str, int], int] = defaultdict(int)
    for _, one in asked:
        beats_asked[one.phone, one.speaker] += 1
    made: list[Choice] = []
    for beat, one in asked:
        if one.said_by is None:
            continue
        local = one.phone, one.speaker
        before: dict[str, list[LocalSpeakerExample]] = defaultdict(list)
        for other in by_beat[beat]:
            key = other.phone, other.speaker
            if key != local and other.said_by is not None and (decided[key] < decided[local] or first[key] < beat):
                before[other.said_by].append(other)
        speakers = [speaker for speaker, theirs in before.items() if not any(at_once(one, o) for o in theirs)]
        voices = tuple(Pooled.together(o.pooled for o in before[speaker]) for speaker in speakers)
        right = speakers.index(one.said_by) if one.said_by in speakers else None
        made.append(Choice(one.pooled, voices, right, 1 / beats_asked[local]))
    return made


def fitted(examples: Iterable[TrainingExamples]) -> VoiceDecisionNumbers:
    """The Voice decision's most likely Coefficients on Clips' training examples `examples`, finite even if they lean
    all one way. Raises Stopped for Clips with no Local speaker said by a Speaker."""
    choices = [choice for clip in examples for choice in choices_of(clip)]
    if not choices:
        raise Stopped(
            "The Clips hold no Local speaker who said a word of their Reference, so the Voice decision can't be fitted "
            "on them."
        )
    learned = _fit(choices)
    return VoiceDecisionNumbers(*(round(float(each), 4) for each in learned))


def _fit(choices: Sequence[Choice]) -> _Vector:
    """The conditional logit's Coefficients most likely given `choices`: the weight of someone new, and of each input."""
    rows = [
        (
            np.vstack([[1.0, 0.0, 0.0], *([0.0, *inputs_of(choice.local, voice)] for voice in choice.voices)]),
            0 if choice.right is None else choice.right + 1,
            choice.weight,
        )
        for choice in choices
    ]
    learned = np.zeros(3)
    for _ in range(_MOST_ROUNDS):
        slope = _SOLVABLE * learned
        curve = np.eye(3) * _SOLVABLE
        for answers, right, weight in rows:
            weights = answers @ learned
            chances = np.exp(weights - weights.max())
            chances /= chances.sum()
            middle = chances @ answers
            slope -= weight * (answers[right] - middle)
            spread = answers - middle
            curve += weight * (spread.T * chances) @ spread
        step = np.linalg.solve(curve, slope)
        learned -= step
        if np.abs(step).max() < _SETTLED:
            break
    return learned


def _said_by(stretches: Sequence[tuple[float, float]], reference: Sequence[Turn]) -> str | None:
    """The Speaker who said most of the words, by `reference`, within `stretches`; None for no word then."""
    said: dict[str, float] = defaultdict(float)
    for turn in reference:
        for word in turn.words:
            for start, end in stretches:
                overlap = min(end, word.end_s) - max(start, word.start_s)
                if overlap > 0:
                    said[turn.speaker] += overlap
    return max(said, key=lambda speaker: said[speaker]) if said else None
