"""Lining up the words a Clip's people said with those shown, as MeetEval does for tcpWER and greedy tcORC-WER, or in
characters for a language scored in them. Nothing outside knows MeetEval."""

import functools
from collections.abc import Sequence
from typing import Any, NamedTuple, TypedDict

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

# A word counts as right only if the Transcript places it within this many seconds of when it was said: CHiME-8's
# tolerance, set by the decision "Words are scored by tcpWER".
COLLAR_SECONDS = 5.0


class TimedWord(NamedTuple):
    """A word said by, or shown under the Voice, `whose`, from `start` to `end`, in seconds."""

    whose: str
    text: str
    start: float
    end: float


class Unit(NamedTuple):
    """One scoring unit, a word or a character, of the word at place `word` among those lined up, cleaned up."""

    text: str
    word: int


class _Segment(TypedDict):
    """One word as MeetEval takes it, in its own keys, and as it hands it back; `word` is its place among those lined
    up."""

    session_id: str
    speaker: str
    words: str
    start_time: float
    end_time: float
    word: int


# How both alignments have MeetEval time each word.
_TIMED: dict[str, Any] = {
    "reference_sort": "segment",
    "hypothesis_sort": "segment",
    "remove_empty_segments": False,
    "reference_pseudo_word_level_timing": "character_based",
    "hypothesis_pseudo_word_level_timing": "character_based_points",
    "collar": COLLAR_SECONDS,
}


# Kept, as the word scorer's fit cleans each spelling again at every spot it is heard at.
@functools.cache
def scored_text(text: str, language: str) -> str:
    """`text`, written in `language`, as it is scored: cleaned up, each scoring unit, a word or a character, one
    space-separated word of it, as MeetEval scores them; "" if nothing is left."""
    return " ".join(scoring_units(text, language))


# MeetEval's meeteval.wer.tcpwer for one session, from its own public parts and settings, without its refusal past 20
# speakers, which a split Transcript or a Clip of many speakers passes.
def person_by_voice(
    said: Sequence[TimedWord], shown: Sequence[TimedWord], language: str
) -> list[tuple[Unit | None, Unit | None]]:
    """Each unit of the words `said`, in `language`, with the one `shown` tcpWER matched it to, either None when it found
    none, over every pair of a person and the Voice paired with them."""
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
        for person, voice in _paired(people, voices)
        for pair in _aligned(people.get(person, nobody), voices.get(voice, nobody))
    ]


def _paired(people: dict[Any, SegLST], voices: dict[Any, SegLST]) -> list[tuple[Any, Any]]:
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


def _aligned(said: SegLST, shown: SegLST) -> list[tuple[Unit | None, Unit | None]]:
    said, shown = said.filter(lambda word: word["words"]), shown.filter(lambda word: word["words"])
    counted = time_constrained_levenshtein_distance_with_alignment(
        said.T["words"], shown.T["words"], said.T["start_time", "end_time"], shown.T["start_time", "end_time"]
    )
    people, voices = ([Unit(word["words"], word["word"]) for word in words] for words in (said, shown))
    return [
        (None if person is None else people[person], None if voice is None else voices[voice])
        for person, voice in counted["alignment"]
    ]


def any_voice(
    said: Sequence[TimedWord], shown: Sequence[TimedWord], language: str
) -> tuple[dict[tuple[int, int], str], int]:
    """Greedy tcORC-WER, each word `said`, in `language`, free to go to any Voice: the Voice of each unit shown right, by
    its word's place and its own in the word; and how many units `shown` nobody said."""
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

    # Zipped as MeetEval zips them, not strictly: an empty segment's words and times can differ in length.
    def units(word: Any) -> list[tuple[Any, float, float]]:
        return list(zip(word["words"], word["start_time"], word["end_time"], strict=False))

    # Each unit timed, with its word's place, and, of a word said, its own in the word.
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
                # MeetEval numbers the voices, so each is named again by the word shown.
                right[given[person][1]] = shown[stream[voice][1]].whose
    assert wrong + inserted == errors, "greedy tcORC-WER's alignments count its wrong words"
    return right, inserted


# MeetEval scores sessions; each Clip is scored alone, as one.
_SESSION = "clip"
# MeetEval takes a session with no segment for a missing one, so a Transcript with no words is one empty segment.
_NOTHING_SHOWN = _Segment(session_id=_SESSION, speaker="nobody", words="", start_time=0.0, end_time=0.0, word=0)


def _segments(words: Sequence[TimedWord], language: str) -> list[_Segment]:
    """Each of `words` with text left once cleaned up, its text the units `language` is scored in."""
    return [
        _Segment(
            session_id=_SESSION,
            speaker=word.whose,
            words=cleaned,
            start_time=word.start,
            end_time=word.end,
            word=place,
        )
        for place, word in enumerate(words)
        if (cleaned := scored_text(word.text, language))
    ]
