"""Fitting the Voice decision and the word scorer: Clips' training examples in, their Coefficients out. Both are asked as
the app asks them: the decision of each Local speaker as its speech grows, against Voices of one Speaker each by the
Reference; the word scorer of every spot of each Speaker's row, lined up by the app's own code, never of rows
who-said-it made."""

import bisect
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from voicewell.benchmark.clips import Word
from voicewell.benchmark.fitting.examples import LocalSpeakerExample, TrainingExamples
from voicewell.benchmark.scoring.alignment import COLLAR_SECONDS, scored_text
from voicewell.benchmark.stopped import Stopped
from voicewell.session.transcript import VoiceDecisionNumbers
from voicewell.session.transcript.voice_decision import Pooled, at_once, inputs_of, to_ask
from voicewell.session.transcript.word_scorer import Kind, Spot, WordScorerNumbers, spots_of

# The most rounds a fit takes, and the largest step of a fit settled: guessed, not measured, as a fit settles in a
# handful of rounds and a smaller step moves no number rounded to 4 places.
_MOST_ROUNDS = 100
_SETTLED = 1e-10
# Added to each weight's curvature so it can always be solved, and so Clips that tell people apart perfectly still give
# finite weights: about one example's worth, too little to move a fit that has an answer. Guessed.
_SOLVABLE = 1e-3

type _Vector = npt.NDArray[np.float64]
type _Matrix = npt.NDArray[np.float64]


@dataclass(frozen=True)
class Choice:
    """One choice a scorer makes, as the Reference answers it: each answer's inputs, one row each; the right answer's place;
    and how much it weighs."""

    inputs: _Matrix
    right: int
    weight: float


@dataclass(frozen=True)
class Choices:
    """Every choice one Clip asks of the Voice decision, and of the word scorer."""

    voices: tuple[Choice, ...]
    words: tuple[Choice, ...]


@dataclass(frozen=True)
class Scorers:
    """The Voice decision's and the word scorer's Coefficients, fitted on the same Clips."""

    decision: VoiceDecisionNumbers
    word_scorer: WordScorerNumbers


def choices_of(examples: TrainingExamples) -> Choices:
    """Every choice one Clip asks of either scorer, answered by its Reference."""
    return Choices(tuple(_voice_choices(examples.local_speakers)), tuple(_word_choices(examples)))


def fitted(clips: Sequence[Choices]) -> Scorers:
    """Both scorers' most likely Coefficients on the choices of `clips`, finite even if they lean all one way, as the app
    shows the likeliest. Raises Stopped for Clips with no Local speaker said by a Speaker, or no word heard."""
    voices = [choice for clip in clips for choice in clip.voices]
    if not voices:
        raise Stopped(
            "The Clips hold no Local speaker who said a word of their Reference, so the Voice decision can't be fitted "
            "on them."
        )
    words = [choice for clip in clips for choice in clip.words]
    if not words:
        raise Stopped("The Clips hold no word heard, so the word scorer can't be fitted on them.")
    return Scorers(VoiceDecisionNumbers(*_fit(voices)), WordScorerNumbers(*_fit(words)))


def _word_choices(examples: TrainingExamples) -> list[Choice]:
    """Every spot of one Clip's Speakers' rows, lined up as the app weighs them beat by beat, answered by the word said
    there by the Reference: its candidate, or nothing said here if none; one where no candidate was said is left out."""
    made = []
    for spoken in examples.rows:
        spots = sorted((spot for words in spoken.weighed for spot in spots_of(words)), key=lambda spot: spot.middle)
        lined_up = _lined_up(spots, spoken.said, examples.language)
        for place, spot in enumerate(spots):
            said = lined_up.get(place)
            answers = [
                candidate.kind is Kind.NOTHING
                if said is None
                else scored_text(candidate.spelling, examples.language) == said
                for candidate in spot.candidates
            ]
            # A wrong word shown there costs the Word error rate what showing nothing does, so the spot teaches nothing.
            if any(answers):
                inputs = np.array([candidate.inputs for candidate in spot.candidates])
                made.append(Choice(inputs, answers.index(True), 1.0))
    return made


def _lined_up(spots: Sequence[Spot], reference: Sequence[Word], language: str) -> dict[int, str]:
    """The word of `reference`, cleaned up, at each of `spots` it lines up with, by place, in order: most shown right within
    tcpWER's collar, then most others given a spot whose middle lies within them, then spots nearest their words."""
    said = [(cleaned, word) for word in reference if (cleaned := scored_text(word.text, language))]
    middles = [spot.middle for spot in spots]
    spellings = [{scored_text(c.spelling, language) for c in spot.candidates if c.kind is Kind.WORD} for spot in spots]
    # The best line-up of the said words so far ending at each spot, kept as a running best by spot, so each said word
    # finds the best before its spots in a few steps rather than one per spot.
    best: list[tuple[tuple[int, int, float], int]] = [((0, 0, 0.0), -1)] * (len(spots) + 1)
    pairs: list[tuple[int, int, int]] = []

    def best_before(spot: int) -> tuple[tuple[int, int, float], int]:
        found = ((0, 0, 0.0), -1)
        while spot > 0:
            found = max(found, best[spot])
            spot -= spot & -spot
        return found

    for number, (text, word) in enumerate(said):
        low = bisect.bisect_left(middles, word.start_s - COLLAR_SECONDS)
        high = bisect.bisect_right(middles, word.end_s + COLLAR_SECONDS)
        middle = (word.start_s + word.end_s) / 2
        grown = []
        for spot in range(low, high):
            right = text in spellings[spot]
            if not right and not word.start_s <= middles[spot] <= word.end_s:
                continue
            (shown_right, given, apart), before = best_before(spot)
            grown.append((spot, (shown_right + right, given + 1, apart - abs(middles[spot] - middle)), before))
        for spot, value, before in grown:
            pairs.append((number, spot, before))
            place = spot + 1
            while place <= len(spots):
                best[place] = max(best[place], (value, len(pairs) - 1))
                place += place & -place
    lined_up = {}
    _, pair = best_before(len(spots))
    while pair >= 0:
        number, spot, pair = pairs[pair]
        lined_up[spot] = said[number][0]
    return lined_up


def _voice_choices(local_speakers: Sequence[LocalSpeakerExample]) -> list[Choice]:
    """Every Voice decision one Clip asks: each Local speaker at each beat its speech grew, against someone new, then one
    Voice per Speaker of the others decided by then, as the app asks; each Local speaker weighs 1 over its beats."""
    by_beat: dict[int, list[LocalSpeakerExample]] = defaultdict(list)
    for one in local_speakers:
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
        voices = [Pooled.together(o.pooled for o in before[speaker]) for speaker in speakers]
        right = speakers.index(one.said_by) + 1 if one.said_by in speakers else 0
        answers = [[1.0, 0.0, 0.0], *([0.0, *inputs_of(one.pooled, voice)] for voice in voices)]
        made.append(Choice(np.vstack(answers), right, 1 / beats_asked[local]))
    return made


def _fit(choices: Sequence[Choice]) -> list[float]:
    """The conditional logit's Coefficients most likely given `choices`, to 4 places."""
    # Choices with as many answers are weighed together, as one block.
    by_size: dict[int, list[Choice]] = defaultdict(list)
    for choice in choices:
        by_size[len(choice.inputs)].append(choice)
    blocks = [
        (
            np.stack([one.inputs for one in alike]),
            np.array([one.right for one in alike]),
            np.array([one.weight for one in alike]),
        )
        for alike in by_size.values()
    ]
    size = choices[0].inputs.shape[1]
    learned = np.zeros(size)
    for _ in range(_MOST_ROUNDS):
        slope = _SOLVABLE * learned
        curve = np.eye(size) * _SOLVABLE
        for answers, right, weight in blocks:
            weights = answers @ learned
            chances = np.exp(weights - weights.max(axis=1, keepdims=True))
            chances /= chances.sum(axis=1, keepdims=True)
            middle = np.einsum("nk,nkd->nd", chances, answers)
            slope -= weight @ (answers[np.arange(len(right)), right] - middle)
            spread = answers - middle[:, None, :]
            curve += np.einsum("n,nk,nkd,nke->de", weight, chances, spread, spread)
        step = np.linalg.solve(curve, slope)
        learned -= step
        if np.abs(step).max() < _SETTLED:
            break
    return [round(float(each), 4) for each in learned]
