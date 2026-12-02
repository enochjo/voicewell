"""Scoring one played Test clip against its Answer key: its Saved lines by tcpWER with a 5-second collar, after the
same English text clean-up on both sides that CHiME-8 uses, so the score means what published ones mean, with the
measures that explain it beside it (ADR 142); and Final, from what its Phones showed (ADR 143)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, NamedTuple

import numpy as np
import scipy.optimize
from meeteval.io import SegLST
from meeteval.wer import ErrorRate, combine_error_rates
from meeteval.wer.matching import time_constrained_levenshtein_distance_with_alignment
from meeteval.wer.matching.greedy_combination_matching import (
    greedy_time_constrained_combination_matching,
    initialize_assignment,
)
from meeteval.wer.preprocess import preprocess
from meeteval.wer.wer.time_constrained import align, time_constrained_siso_levenshtein_distance

# CHiME-8's own clean-up, copied unchanged from chime-utils at commit 1528824 (github.com/chimechallenge/chime-utils,
# chime_utils/text_norm/whisper_like, MIT licence): that package can't be installed without its tools for other
# challenges.
from voicewell.bench.replaying.scoring.chime8_text_cleanup import EnglishTextNormalizer
from voicewell.bench.replaying.test_clip_set import AnswerLine, BestHearing
from voicewell.played_table import PlayedTable

__all__ = ["ClipScore", "score"]

# A word counts as right only if the Transcript places it within this many seconds of when it was said (ADR 142).
COLLAR_SECONDS = 5.0

# MeetEval scores sessions; each Test clip is scored alone, as one.
SESSION = "test clip"

# CHiME-8's copy is untyped, and kept unchanged (ADR 142).
_clean_up = EnglishTextNormalizer()  # type: ignore[no-untyped-call]


@dataclass(frozen=True)
class ClipScore:
    """One Test clip's score. Of the `words_said` in its Answer key, after the clean-up, the Transcript has
    `wrong_words` by tcpWER and `wrong_words_whoever_said_them` by greedy tcORC-WER, never more than tcpWER's.
    tcpWER's wrong words are the `missed_words` said but not in the Transcript, the `extra_words` in it but not said,
    of which `overheard_copy_words` are Overheard copies, words said at that moment that the Transcript keeps more than
    once, and the `misheard_words` in it as a different word. `wrong_phone_words` of the Transcript's words were taken
    from a Phone other than the one that heard whoever said them best. Each word tcpWER counts as right was first shown
    by a Phone in a Saved line `finals` seconds after it was said, in no particular order (ADR 143)."""

    words_said: int
    wrong_words: int
    wrong_words_whoever_said_them: int
    missed_words: int
    extra_words: int
    misheard_words: int
    overheard_copy_words: int
    wrong_phone_words: int
    finals: tuple[float, ...]

    @property
    def tcpwer(self) -> float:
        """The headline: the share of the words said that the Transcript got wrong or credited to the wrong person."""
        return self.wrong_words / self.words_said

    @property
    def greedy_tcorc_wer(self) -> float:
        """The share of the words said that the Transcript got wrong, whoever it credited them to, by a fast reckoning
        of tcORC-WER that can come out a little above the exact one but never below (ADR 142)."""
        return self.wrong_words_whoever_said_them / self.words_said

    @property
    def wrong_person(self) -> float:
        """The share of the words said that the Transcript got right but credited to the wrong person: tcpWER less
        greedy tcORC-WER."""
        return self.tcpwer - self.greedy_tcorc_wer

    @property
    def missed(self) -> float:
        """The share of the words said that tcpWER counts as missed."""
        return self.missed_words / self.words_said

    @property
    def extra(self) -> float:
        """The extra words tcpWER counts, as a share of the words said."""
        return self.extra_words / self.words_said

    @property
    def misheard(self) -> float:
        """The share of the words said that tcpWER counts as misheard."""
        return self.misheard_words / self.words_said

    @property
    def overheard_copies(self) -> float:
        """The Overheard copies within extra, as a share of the words said."""
        return self.overheard_copy_words / self.words_said

    @property
    def wrong_phone(self) -> float:
        """The words taken from a Phone other than the one that heard whoever said them best, as a share of the words
        said."""
        return self.wrong_phone_words / self.words_said

    @property
    def final_typical_s(self) -> float | None:
        """Final, typically: the median of the `finals`, in seconds; None when no word was right."""
        return float(np.median(self.finals)) if self.finals else None

    @property
    def final_slowest_s(self) -> float | None:
        """Final, for the slowest one word in ten: the 90th percentile of the `finals`, in seconds; None when no word
        was right."""
        return float(np.percentile(self.finals, 90)) if self.finals else None


def score(
    played: PlayedTable,
    answer_key: Sequence[AnswerLine],
    best_hearing: BestHearing,
) -> ClipScore:
    """A clip `played` scored against `answer_key`: its Saved lines, the Transcript, by tcpWER and greedy tcORC-WER
    (ADR 142), however many people said it and however many Temporary voices it is credited to, and by its wrong
    Phone choices against `best_hearing`, which gives the Phone that heard a person of `answer_key` best at a moment,
    or None when none did; and by Final, from what its Phones showed (ADR 143).

    For tcpWER every Temporary voice is paired with the Answer key person it fits best, and a word is wrong when
    misheard, missed, extra, credited to the wrong person, or placed more than 5 seconds from when it was said.
    Greedy tcORC-WER is the same whoever each word is credited to. Both sides are cleaned up by CHiME-8's English text
    clean-up first, each word on its own with its own timing, so a word the clean-up drops, such as "um", is neither
    said nor heard. An extra word is an Overheard copy when someone said the same word over any of the time the
    Transcript says it was said, and the Transcript keeps that word more than once over that time, in any voice, as
    when a second Phone overheard it: a word credited to the wrong person but kept once is not. A right word's Final
    runs from the end of its saying in the Answer key to the first moment any of the Phones showed it in a Saved line,
    on the session's clock, as `played` shows every Saved line (ADR 143). A word of the Transcript is a wrong Phone
    choice when someone said it over any of the time the Transcript says it was said, the first such in the Answer
    key, and it was taken from a Phone other than the one that heard them best as they started saying it; whoever it
    is credited to. An Answer key with no words left is a bug.
    """
    # Cleaned word by word, unlike CHiME-8's line by line, since both sides here time every word: each keeps its own
    # timing rather than one spread evenly over a line up to 20 s long. Only clean-ups that join words differ.
    said = _segments(
        _Spoken(line.speaker, word.text, word.start_s, word.end_s) for line in answer_key for word in line.words
    )
    # When each Saved line, by its id, was first shown by any Phone.
    first_shown: dict[int, float] = {}
    for shown in sorted((shown for record in played.shown.values() for shown in record), key=lambda shown: shown.at):
        for line in shown.lines:
            first_shown.setdefault(line.id, shown.at)
    # The Saved lines in the order said, as the Transcript holds them, each known by its id, its place as saved.
    assert len(first_shown) == len(played.saved), "playing a table shows every Saved line (ADR 143)"
    in_order = sorted(enumerate(played.saved), key=lambda numbered: numbered[1].words[0].start)
    heard = _segments(
        _Spoken(f"voice {line.voice}", word.text, word.start, word.end, first_shown[number], word.phone)
        for number, line in in_order
        for word in line.words
    )
    assert said, "an Answer key always has words"
    # MeetEval takes a session with no segment for a missing one, so a Transcript with no words is one empty segment.
    nothing_heard = {"session_id": SESSION, "speaker": "nobody", "words": "", "start_time": 0.0, "end_time": 0.0}
    scored_heard = heard or [nothing_heard]
    pairs, scored = _tcpwer(said, scored_heard)
    whoever = _greedy_tcorc_wer_errors(said, scored_heard)
    # MeetEval's word-by-word alignment within each pairing of a person and a voice, with tcpWER's collar and word
    # timing, so the one tcpWER counts by. MeetEval passes each word's other values through it, as it promises, so
    # each keeps when it was said and when a Phone first showed it.
    aligned = [
        pair
        for person, voice in pairs
        for pair in align(
            [word for word in said if word["speaker"] == person],
            [word for word in heard if word["speaker"] == voice],
            collar=COLLAR_SECONDS,
            style="seglst",
        )
    ]
    said_words = [word for word, _ in aligned if word is not None]

    def the_same_word_then(one: dict[str, Any], other: dict[str, Any]) -> bool:
        """Whether `one` and `other` are the same word over any of the same time."""
        return bool(
            one["words"] == other["words"] and one["said"][0] < other["said"][1] and other["said"][0] < one["said"][1]
        )

    def an_overheard_copy(extra: dict[str, Any]) -> bool:
        """Whether someone said `extra` over any of its time and the Transcript keeps it more than once then, itself
        one of them."""
        return any(the_same_word_then(extra, said) for said in said_words) and (
            sum(the_same_word_then(extra, other) for other in heard) > 1
        )

    overheard = [extra for nobody, extra in aligned if nobody is None and an_overheard_copy(extra)]

    def from_a_wrong_phone(word: dict[str, Any]) -> bool:
        """Whether `word` was taken from a Phone other than the one that heard whoever said it best."""
        sayer = next((one for one in said if the_same_word_then(one, word)), None)
        return sayer is not None and best_hearing.phone(sayer["speaker"], sayer["said"][0]) not in (None, word["phone"])

    return ClipScore(
        words_said=scored.length,
        wrong_words=scored.errors,
        wrong_words_whoever_said_them=whoever,
        missed_words=scored.deletions,
        extra_words=scored.insertions,
        misheard_words=scored.substitutions,
        overheard_copy_words=len(overheard),
        wrong_phone_words=sum(from_a_wrong_phone(word) for word in heard),
        finals=tuple(
            word["shown"] - person["said"][1]
            for person, word in aligned
            if person is not None and word is not None and person["words"] == word["words"]
        ),
    )


# MeetEval's meeteval.wer.tcpwer and meeteval.wer.greedy_tcorcwer for one session, from its own public parts and
# settings, without its refusal past 20 and 10 speakers, which a split Transcript or the Big table passes (ADR 142).


def _tcpwer(said: list[dict[str, Any]], heard: list[dict[str, Any]]) -> tuple[list[tuple[Any, Any]], ErrorRate]:
    """tcpWER of `heard` against `said`, each a session's segments of one word: the person paired with each voice,
    either None when unpaired, and the errors summed over the pairs."""
    people, voices, _, _ = preprocess(
        SegLST(said),
        SegLST(heard),
        keep_keys=("start_time", "end_time", "words", "speaker"),
        remove_empty_segments=False,
        reference_sort="segment",
        hypothesis_sort="segment",
        collar=COLLAR_SECONDS,
        reference_pseudo_word_level_timing="character_based",
        hypothesis_pseudo_word_level_timing="character_based_points",
        segment_representation="word",
    )
    people, voices = people.groupby("speaker"), voices.groupby("speaker")
    pairs = _paired(people, voices)
    nobody = SegLST([])
    errors = combine_error_rates(
        *(_error_rate(people.get(person, nobody), voices.get(voice, nobody)) for person, voice in pairs)
    )
    return pairs, errors


def _paired(people: dict[Any, SegLST], voices: dict[Any, SegLST]) -> list[tuple[Any, Any]]:
    """Each person paired with a voice so the fewest words are wrong over all the pairs, by the time-constrained
    distance tcpWER counts, as MeetEval pairs them; the person or voice None when there are fewer of one than the
    other."""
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


def _error_rate(said: SegLST, heard: SegLST) -> ErrorRate:
    """The errors in one voice's words, `heard`, against one person's, `said`, by the time-constrained distance
    tcpWER counts, as MeetEval counts them."""
    said, heard = said.filter(lambda word: word["words"]), heard.filter(lambda word: word["words"])
    counted = time_constrained_levenshtein_distance_with_alignment(
        said.T["words"], heard.T["words"], said.T["start_time", "end_time"], heard.T["start_time", "end_time"]
    )
    return ErrorRate(
        counted["total"],
        len(said),
        insertions=counted["insertions"],
        deletions=counted["deletions"],
        substitutions=counted["substitutions"],
        reference_self_overlap=None,
        hypothesis_self_overlap=None,
    )


def _greedy_tcorc_wer_errors(said: list[dict[str, Any]], heard: list[dict[str, Any]]) -> int:
    """The errors greedy tcORC-WER counts in `heard` against `said`, each a session's segments of one word."""
    words, streams, _, _ = preprocess(
        SegLST(said),
        SegLST(heard),
        keep_keys=("words", "segment_index", "speaker", "start_time", "end_time"),
        reference_sort="segment",
        hypothesis_sort="segment",
        segment_representation="segment",
        segment_index="segment",
        remove_empty_segments=False,
        convert_to_int=True,
        reference_pseudo_word_level_timing="character_based",
        hypothesis_pseudo_word_level_timing="character_based_points",
        collar=COLLAR_SECONDS,
    )
    streams = streams.groupby("speaker")
    # Zipped as MeetEval zips them, not strictly: an empty segment's words and times can differ in length.
    errors, _ = greedy_time_constrained_combination_matching(
        [list(zip(*word, strict=False)) for word in words.T["words", "start_time", "end_time"]],
        [
            [
                timed
                for timed_words in stream.T["words", "start_time", "end_time"]
                for timed in zip(*timed_words, strict=False)
            ]
            for stream in streams.values()
        ],
        initial_assignment=initialize_assignment(words, streams, initialization="tcp"),
    )
    return int(errors)


class _Spoken(NamedTuple):
    """One word as said or as heard: who said it, or the voice credited with it, its text and when it was said; and
    when a Phone first showed it, if any did, and the Phone it was taken from, if it was heard."""

    speaker: str
    text: str
    start: float
    end: float
    shown: float | None = None
    phone: str | None = None


def _segments(words: Iterable[_Spoken]) -> list[dict[str, Any]]:
    """Each word, cleaned up, as one of MeetEval's segments of one session, which MeetEval takes as a dict, with when
    it was said kept beside the timing MeetEval works on, and when a Phone first showed it and the Phone it was taken
    from, if it was heard; leaving out words cleaned up to nothing."""
    segments = []
    for word in words:
        if cleaned := _clean_up(word.text):
            segments.append(
                {
                    "session_id": SESSION,
                    "speaker": word.speaker,
                    "words": cleaned,
                    "start_time": word.start,
                    "end_time": word.end,
                    "said": (word.start, word.end),
                    "shown": word.shown,
                    "phone": word.phone,
                }
            )
    return segments
