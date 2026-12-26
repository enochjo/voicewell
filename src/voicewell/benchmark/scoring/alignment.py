import functools
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np
import scipy.optimize
from meeteval.io import SegLST
from meeteval.wer.matching import time_constrained_levenshtein_distance_with_alignment
from meeteval.wer.matching.greedy_combination_matching import (
    greedy_time_constrained_combination_matching,
    initialize_assignment,
)
from meeteval.wer.preprocess import preprocess
from meeteval.wer.wer.time_constrained import time_constrained_siso_levenshtein_distance

from voicewell.benchmark.scoring.units import scoring_units

COLLAR_SECONDS = 5.0


class TimedWord(NamedTuple):
    whose: str
    text: str
    start: float
    end: float


class Unit(NamedTuple):
    text: str
    word: int


@dataclass(frozen=True)
class UnderAnyVoice:
    right: Mapping[tuple[int, int], str]
    inserted: int


type _Segment = dict[str, str | float]
type _Segments = Iterable[_Segment]

_TIMED: Mapping[str, object] = {
    "reference_sort": "segment",
    "hypothesis_sort": "segment",
    "remove_empty_segments": False,
    "reference_pseudo_word_level_timing": "character_based",
    "hypothesis_pseudo_word_level_timing": "character_based_points",
    "collar": COLLAR_SECONDS,
}


@functools.cache
def scored_text(text: str, *, language: str) -> str:
    return " ".join(scoring_units(text, code=language))


def person_by_voice(
    said: Sequence[TimedWord], *, shown: Sequence[TimedWord], language: str
) -> list[tuple[Unit | None, Unit | None]]:
    people, voices, _, _ = preprocess(
        SegLST(_segments(said, language)),
        SegLST(_segments(shown, language) or [_NOTHING_SHOWN]),
        keep_keys=("start_time", "end_time", "words", "speaker", "word"),
        segment_representation="word",
        **_TIMED,
    )
    people, voices = people.groupby("speaker"), voices.groupby("speaker")
    nobody = SegLST([])
    return [
        pair
        for person, voice in _paired(people, voices=voices)
        for pair in _aligned(people.get(person, nobody), shown=voices.get(voice, nobody))
    ]


def _paired(
    people: Mapping[str | None, _Segments], *, voices: Mapping[str | None, _Segments]
) -> list[tuple[str | None, str | None]]:
    side = max(len(people), len(voices))
    padded_people = [*people, *[None] * (side - len(people))]
    padded_voices = [*voices, *[None] * (side - len(voices))]
    nobody = SegLST([])
    distances = np.array(
        [
            [
                time_constrained_siso_levenshtein_distance(people.get(person, nobody), voices.get(voice, nobody))
                for voice in padded_voices
            ]
            for person in padded_people
        ]
    )
    rows, columns = scipy.optimize.linear_sum_assignment(distances)
    return [(padded_people[row], padded_voices[column]) for row, column in zip(rows, columns, strict=True)]


def _aligned(said: _Segments, *, shown: _Segments) -> list[tuple[Unit | None, Unit | None]]:
    said, shown = [unit for unit in said if unit["words"]], [unit for unit in shown if unit["words"]]
    counted = time_constrained_levenshtein_distance_with_alignment(
        [unit["words"] for unit in said],
        [unit["words"] for unit in shown],
        [(unit["start_time"], unit["end_time"]) for unit in said],
        [(unit["start_time"], unit["end_time"]) for unit in shown],
    )
    people, voices = ([Unit(str(unit["words"]), int(unit["word"])) for unit in side] for side in (said, shown))
    return [
        (None if person is None else people[person], None if voice is None else voices[voice])
        for person, voice in counted["alignment"]
    ]


def any_voice(said: Sequence[TimedWord], *, shown: Sequence[TimedWord], language: str) -> UnderAnyVoice:
    words, streams, _, _ = preprocess(
        SegLST(_segments(said, language)),
        SegLST(_segments(shown, language) or [_NOTHING_SHOWN]),
        keep_keys=("words", "segment_index", "speaker", "start_time", "end_time", "word"),
        segment_representation="segment",
        segment_index="segment",
        convert_to_int=True,
        **_TIMED,
    )
    grouped = streams.groupby("speaker")

    def units(word: Mapping[str, Sequence[float]]) -> list[tuple[float, float, float]]:
        return list(zip(word["words"], word["start_time"], word["end_time"], strict=False))

    said_words = [[(unit, (word["word"], part)) for part, unit in enumerate(units(word))] for word in words]
    shown_words = [[(unit, word["word"]) for word in stream for unit in units(word)] for stream in grouped.values()]
    errors, assignment = greedy_time_constrained_combination_matching(
        [[unit for unit, _ in word] for word in said_words],
        [[unit for unit, _ in stream] for stream in shown_words],
        initial_assignment=initialize_assignment(words, grouped, initialization="tcp"),
    )
    right: dict[tuple[int, int], str] = {}
    wrong = inserted = 0
    for number, stream in enumerate(shown_words):
        given = [each for word, to in zip(said_words, assignment, strict=True) if to == number for each in word]
        counted = time_constrained_levenshtein_distance_with_alignment(
            [unit[0] for unit, _ in given],
            [unit[0] for unit, _ in stream],
            [unit[1:] for unit, _ in given],
            [unit[1:] for unit, _ in stream],
        )
        for person, voice in counted["alignment"]:
            if person is None:
                inserted += 1
            elif voice is None or given[person][0][0] != stream[voice][0][0]:
                wrong += 1
            else:
                right[given[person][1]] = shown[stream[voice][1]].whose
    assert wrong + inserted == errors, "greedy tcORC-WER's alignments count its wrong words"
    return UnderAnyVoice(right, inserted)


def _segment(word: TimedWord, cleaned: str, place: int) -> _Segment:
    return {
        "session_id": "clip",
        "speaker": word.whose,
        "words": cleaned,
        "start_time": word.start,
        "end_time": word.end,
        "word": place,
    }


_NOTHING_SHOWN = _segment(TimedWord("nobody", "", 0.0, 0.0), "", 0)


def _segments(words: Sequence[TimedWord], language: str) -> list[_Segment]:
    return [
        _segment(word, cleaned, place)
        for place, word in enumerate(words)
        if (cleaned := scored_text(word.text, language=language))
    ]
