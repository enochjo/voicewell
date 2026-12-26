from collections import Counter, defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from voicewell.benchmark.fitting.examples import LocalSpeakerExample, TrainingExamples, training_examples
from voicewell.benchmark.fitting.lining_up import lined_up
from voicewell.benchmark.machine import Stopped
from voicewell.benchmark.scoring.alignment import scored_text
from voicewell.benchmark.stored_outputs.transcripts import Transcripts
from voicewell.benchmark.test_set import Clip
from voicewell.session.config import Config
from voicewell.session.transcript import Scorers, VoiceDecisionNumbers
from voicewell.session.transcript.voice_decision import LastAsked, Pooled, at_once, inputs_of
from voicewell.session.transcript.word_scorer import WordScorerNumbers, spots_of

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
        said_at = lined_up(spots, spoken.said, language=examples.language)
        for place, spot in enumerate(spots):
            said = said_at.get(place)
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


@dataclass(frozen=True)
class _Decided:
    place: int
    beat: int

    def came_before(self, own: "_Decided", *, asked_at: int) -> bool:
        return self.place < own.place or (self != own and self.beat < asked_at)


def _voice_choices(local_speakers: Sequence[LocalSpeakerExample]) -> list[Choice]:
    by_beat: dict[int, list[LocalSpeakerExample]] = defaultdict(list)
    for one in local_speakers:
        by_beat[one.beat].append(one)
    decided: dict[tuple[str, int], _Decided] = {}
    last_asked = LastAsked[tuple[str, int]]()
    asked: list[LocalSpeakerExample] = []
    for beat, here in sorted(by_beat.items()):
        by_local = {(one.phone, one.speaker): one for one in here}
        for local in last_asked.ask_changed({local: one.pooled for local, one in by_local.items()}):
            decided.setdefault(local, _Decided(len(decided), beat))
            asked.append(by_local[local])
    times_asked = Counter((one.phone, one.speaker) for one in asked)

    def had_voices_before(one: LocalSpeakerExample) -> list[LocalSpeakerExample]:
        own = decided[one.phone, one.speaker]
        return [
            other
            for other in by_beat[one.beat]
            if decided[other.phone, other.speaker].came_before(own, asked_at=one.beat)
        ]

    made: list[Choice] = []
    for one in asked:
        if one.said_by is not None:
            voices = _voices_it_could_join(one, had_voices_before(one))
            inputs = inputs_of(one.pooled, voices)
            right = list(inputs).index(one.said_by if one.said_by in voices else None)
            made.append(Choice(np.array([*inputs.values()]), right, 1 / times_asked[one.phone, one.speaker]))
    return made


def _voices_it_could_join(one: LocalSpeakerExample, others: Sequence[LocalSpeakerExample]) -> dict[str, Pooled]:
    by_speaker: dict[str, list[LocalSpeakerExample]] = defaultdict(list)
    for other in others:
        if other.said_by is not None:
            by_speaker[other.said_by].append(other)
    return {
        speaker: Pooled.together(other.pooled for other in theirs)
        for speaker, theirs in by_speaker.items()
        if not any(at_once(one, other) for other in theirs)
    }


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
