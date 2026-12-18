"""Fitting the Voice decision and the word scorer: Clips' training examples in, their Coefficients out, knowing nothing
of files, the Mac or the Home shelf. Both are asked as the app asks them: the decision of each Local speaker as its
speech grows, against Voices of one Speaker each by the Reference; the word scorer of every spot of each Speaker's row
by the Reference, lined up by the app's own code as the app made them final, never of rows who-said-it made."""

import bisect
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from voicewell.benchmark.clips import Turn
from voicewell.benchmark.scoring import COLLAR_SECONDS, scored_text
from voicewell.benchmark.stopped import Stopped
from voicewell.played_table import LocalSpeakerAsked, WordsTaken
from voicewell.transcript import VoiceDecisionNumbers
from voicewell.transcript.voice_decision import Pooled, at_once, inputs_of, to_ask
from voicewell.transcript.word_scorer import HeardWord, Kind, Spot, WordScorerNumbers, spots_of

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
class SaidWord:
    """A word of the Reference: its text cleaned up as the Benchmark scores it, and when it was said."""

    text: str
    start: float
    end: float


@dataclass(frozen=True)
class SpeakersRow:
    """One Speaker's row by the Reference: the words heard in their speech, from every Phone's Grid runs, that the app
    weighed to show, those weighed at each beat apart, as the app lines them up; and the words they said, in order."""

    weighed: tuple[tuple[HeardWord, ...], ...]
    said: tuple[SaidWord, ...]


@dataclass(frozen=True)
class TrainingExamples:
    """The training examples of the Clip named `clip`: every Local speaker as each beat left it, in the order heard;
    and each Speaker's row."""

    clip: str
    local_speakers: tuple[LocalSpeakerExample, ...]
    rows: tuple[SpeakersRow, ...]


@dataclass(frozen=True)
class Choice:
    """One Voice decision the app makes, as the Reference answers it: a Local speaker's speech pooled; each Voice it may
    join, pooled; the right one's place among them, None for someone new; and how much it weighs in the fit."""

    local: Pooled
    voices: tuple[Pooled, ...]
    right: int | None
    weight: float


@dataclass(frozen=True)
class WordChoice:
    """One spot the word scorer is asked about, as the Reference answers it: each candidate's inputs, one row each, and
    the right one's place among them."""

    inputs: _Matrix
    right: int


@dataclass(frozen=True)
class _Choice:
    """One choice as fitted: each answer's inputs, one row each; the right answer's place; and how much it weighs."""

    inputs: _Matrix
    right: int
    weight: float


def examples_of(
    clip: str,
    asked: Sequence[Sequence[LocalSpeakerAsked]],
    taken: Sequence[WordsTaken],
    reference: Sequence[Turn],
    source: str,
) -> TrainingExamples:
    """The training examples of the Clip named `clip`, said in `source`, from what the app's replay `asked` and
    weighed, `taken`, at each beat, each Local speaker and word given to its Speaker by its Reference, `reference`."""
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
        _rows_of(taken, reference, source),
    )


def _rows_of(taken: Sequence[WordsTaken], reference: Sequence[Turn], source: str) -> tuple[SpeakersRow, ...]:
    """Each Speaker's row of the words `taken`, each beat's apart: a word goes to whoever said most of `reference`'s
    words over it, else to who said the nearest."""
    said = sorted(((turn.speaker, word) for turn in reference for word in turn.words), key=lambda said: said[1].start_s)
    starts = [word.start_s for _, word in said]

    def whose(word: HeardWord) -> str:
        if (speaker := _said_by([(word.start, word.end)], reference)) is not None:
            return speaker
        place = bisect.bisect_left(starts, word.middle)
        near = [said[i] for i in (place - 1, place) if 0 <= i < len(said)]
        return min(near, key=lambda one: abs((one[1].start_s + one[1].end_s) / 2 - word.middle))[0]

    rows: dict[str, list[list[HeardWord]]] = defaultdict(list)
    if said:
        for beat in taken:
            theirs: dict[str, list[HeardWord]] = defaultdict(list)
            for word in beat.words:
                theirs[whose(word)].append(word)
            for speaker, words in theirs.items():
                rows[speaker].append(words)
    return tuple(
        SpeakersRow(
            tuple(tuple(words) for words in weighed),
            tuple(
                SaidWord(cleaned, word.start_s, word.end_s)
                for who, word in said
                if who == speaker and (cleaned := scored_text(word.text, source))
            ),
        )
        for speaker, weighed in sorted(rows.items())
    )


def word_choices_of(examples: TrainingExamples, source: str) -> list[WordChoice]:
    """Every spot of one Clip's Speakers' rows, lined up as the app weighs them beat by beat, answered by the word said
    there by the Reference: its candidate, or nothing said here if none; one where no candidate was said is left out."""
    made = []
    for spoken in examples.rows:
        spots = sorted((spot for words in spoken.weighed for spot in spots_of(words)), key=lambda spot: spot.middle)
        lined_up = _lined_up(spots, spoken.said, source)
        for place, spot in enumerate(spots):
            said = lined_up.get(place)
            kinds = [candidate.kind for candidate in spot.candidates]
            right = (
                kinds.index(Kind.NOTHING)
                if said is None
                else next(
                    (
                        number
                        for number, candidate in enumerate(spot.candidates)
                        if scored_text(candidate.spelling, source) == said.text
                    ),
                    None,
                )
            )
            # A wrong word shown there costs the Word error rate what showing nothing does, so the spot teaches nothing.
            if right is not None:
                made.append(WordChoice(np.array([candidate.inputs for candidate in spot.candidates]), right))
    return made


def _lined_up(spots: Sequence[Spot], said: Sequence[SaidWord], source: str) -> dict[int, SaidWord]:
    """The word `said` at each of `spots` it lines up with, by place, in order: most shown right within tcpWER's collar,
    then most others given a spot whose middle lies within them, then spots nearest their words."""
    middles = [spot.middle for spot in spots]
    spellings = [{scored_text(c.spelling, source) for c in spot.candidates if c.kind is Kind.WORD} for spot in spots]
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

    for number, word in enumerate(said):
        low = bisect.bisect_left(middles, word.start - COLLAR_SECONDS)
        high = bisect.bisect_right(middles, word.end + COLLAR_SECONDS)
        middle = (word.start + word.end) / 2
        grown = []
        for spot in range(low, high):
            right = word.text in spellings[spot]
            if not right and not word.start <= middles[spot] <= word.end:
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
        lined_up[spot] = said[number]
    return lined_up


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
    learned = _fit(
        [
            _Choice(
                np.vstack([[1.0, 0.0, 0.0], *([0.0, *inputs_of(choice.local, voice)] for voice in choice.voices)]),
                0 if choice.right is None else choice.right + 1,
                choice.weight,
            )
            for choice in choices
        ]
    )
    return VoiceDecisionNumbers(*(round(float(each), 4) for each in learned))


def fitted_word_scorer(choices: Sequence[WordChoice]) -> WordScorerNumbers:
    """The word scorer's most likely Coefficients on spots `choices`, finite even if they lean all one way, its inputs
    weighed in each candidate's share of its spot, as the app shows the likeliest. Raises Stopped for no spot."""
    if not choices:
        raise Stopped("The Clips hold no word heard, so the word scorer can't be fitted on them.")
    learned = _fit([_Choice(choice.inputs, choice.right, 1.0) for choice in choices])
    return WordScorerNumbers(*(round(float(each), 4) for each in learned))


def _fit(choices: Sequence[_Choice]) -> _Vector:
    """The conditional logit's Coefficients most likely given `choices`."""
    # Choices with as many answers are weighed together, as one block.
    by_size: dict[int, list[_Choice]] = defaultdict(list)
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
