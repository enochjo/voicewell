import bisect
from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from voicewell.benchmark.fitting.examples import LocalSpeakerExample, TrainingExamples, training_examples
from voicewell.benchmark.machine import Stopped
from voicewell.benchmark.scoring.alignment import COLLAR_SECONDS, scored_text
from voicewell.benchmark.stored_outputs.transcripts import Transcripts
from voicewell.benchmark.test_set import Clip, Word
from voicewell.session.config import Config
from voicewell.session.transcript import Scorers, VoiceDecisionNumbers
from voicewell.session.transcript.voice_decision import Pooled, at_once, inputs_of, to_ask
from voicewell.session.transcript.word_scorer import Spot, WordScorerNumbers, spots_of

_MOST_ROUNDS = 100
_SETTLED = 1e-10
_SOLVABLE = 1e-3

type _Matrix = npt.NDArray[np.float64]


@dataclass(frozen=True)
class Choice:
    inputs: _Matrix
    right: int
    weight: float


@dataclass(frozen=True)
class Choices:
    voices: tuple[Choice, ...]
    words: tuple[Choice, ...]


def choices_in(clips: Sequence[Clip], transcripts: Transcripts, config: Config) -> dict[str, Choices]:
    return {
        examples.clip: Choices(tuple(_voice_choices(examples.local_speakers)), tuple(_word_choices(examples)))
        for examples in training_examples(clips, transcripts, config)
    }


def fitted(clips: Collection[Choices]) -> Scorers:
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
    made = []
    for spoken in examples.rows:
        spots = sorted((spot for words in spoken.weighed for spot in spots_of(words)), key=lambda spot: spot.middle)
        lined_up = _lined_up(spots, spoken.said, examples.language)
        for place, spot in enumerate(spots):
            said = lined_up.get(place)
            answers = [
                said is None
                if candidate.spelling is None
                else scored_text(candidate.spelling, language=examples.language) == said
                for candidate in spot.candidates
            ]
            if any(answers):
                inputs = np.array([candidate.inputs for candidate in spot.candidates])
                made.append(Choice(inputs, answers.index(True), 1.0))
    return made


def _lined_up(spots: Sequence[Spot], reference: Sequence[Word], language: str) -> dict[int, str]:
    said = [(cleaned, word) for word in reference if (cleaned := scored_text(word.text, language=language))]
    middles = [spot.middle for spot in spots]
    spellings = [
        {scored_text(c.spelling, language=language) for c in spot.candidates if c.spelling is not None}
        for spot in spots
    ]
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
    by_beat: dict[int, list[LocalSpeakerExample]] = defaultdict(list)
    for one in local_speakers:
        by_beat[one.beat].append(one)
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
        voices = {speaker: Pooled.together(o.pooled for o in before[speaker]) for speaker in speakers}
        inputs = inputs_of(one.pooled, voices)
        right = list(inputs).index(one.said_by if one.said_by in voices else None)
        made.append(Choice(np.array([*inputs.values()]), right, 1 / beats_asked[local]))
    return made


def _fit(choices: Sequence[Choice]) -> list[float]:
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
