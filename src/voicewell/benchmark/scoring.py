"""Scores one played Clip whole against its Reference, word by word, for the Viewer's Errors."""

import functools
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence, Set
from dataclasses import dataclass
from itertools import repeat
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

from voicewell import languages
from voicewell.benchmark.clips import Clip
from voicewell.benchmark.viewer.file import SpeakerVoices, WrongWord
from voicewell.played_table import Bubble, LineSaved, LiveLine, LiveLineEnded, PlayedTable

# A word counts as right only if the Transcript places it within this many seconds of when it was said: CHiME-8's
# tolerance, set by the decision "Words are scored by tcpWER".
COLLAR_SECONDS = 5.0

# MeetEval scores sessions; each Clip is scored alone, as one.
_SESSION = "clip"

# A line a Phone was sent, by the id of its Live line, as Bubbles hold each line: a Saved line is its Live line's.
type _LineKey = int


@dataclass(frozen=True)
class ClipScore:
    """One Clip scored whole: its words said and the wrong words tcpWER counts. Its said words shown wrong, in the order
    said: as tcpWER counts them, deletions or substitutions, unless counted right with words free to be any voice's,
    then shown as another person's; who is who, so counted; each Saved line's Latency, of its words shown right, by its
    place as saved; and its words shown that nobody said, with words free to be any voice's."""

    words_said: int
    wrong_words: int
    said_wrong: tuple[WrongWord, ...]
    firsts_by_line: tuple[tuple[float, ...], ...]
    who_is_who: tuple[SpeakerVoices, ...]
    words_inserted: int

    @property
    def deletions(self) -> float:
        """Of its words said, the share shown under no Voice at all, whichever they would go under, to four places."""
        deletions = sum(wrong.kind == "deletion" for wrong in self.said_wrong)
        return round(deletions / self.words_said, 4)

    @property
    def insertions(self) -> float:
        """Its words shown that nobody said, under whichever Voice, as a share of its words said, to four places."""
        return round(self.words_inserted / self.words_said, 4)


def score(played: PlayedTable, clip: Clip, source: str) -> ClipScore:
    """`clip`, said in `source`, as `played`, read as heard, scored by one tcpWER alignment (tcpCER in a language scored
    in characters); an extra word goes to the nearest turn in time. An Reference with no words left is a bug."""
    turns = clip.reference
    # Cleaned word by word, unlike CHiME-8's line by line, since both sides here time every word: each keeps its own
    # timing rather than one spread evenly over a line up to 20 s long. Only clean-ups that join words differ.
    said_words = [(number, turn.speaker, word) for number, turn in enumerate(turns) for word in turn.words]
    said = _segments(
        (
            _ScoredWord(speaker, word.text, word.start_s, word.end_s, turn=number, said_word=place)
            for place, (number, speaker, word) in enumerate(said_words)
        ),
        source,
    )
    shown_at = _first_showings(played)
    # A Saved line's id is its place as saved.
    in_order = sorted(enumerate(played.saved), key=lambda numbered: numbered[1].words[0].start)
    heard = _segments(
        (
            _ScoredWord(
                f"voice {line.voice}",
                word.text,
                word.start,
                word.end,
                shown_at[number, place],
                line=number,
            )
            for number, line in in_order
            for place, word in enumerate(line.words)
        ),
        source,
    )
    assert said, "an Reference always has words"
    # MeetEval takes a session with no segment for a missing one, so a Transcript with no words is one empty segment.
    nothing_heard = _Segment(
        session_id=_SESSION,
        speaker="nobody",
        words="",
        start_time=0.0,
        end_time=0.0,
        said=(0.0, 0.0),
        shown=None,
        turn=None,
        line=None,
        said_word=None,
    )
    words_said = wrong_words = 0
    # Each said word tcpWER counts wrong, by its place among the words said and among its own parts once cleaned up.
    wrong: dict[tuple[int, int], tuple[_Segment, _Segment | None]] = {}
    parts: Counter[int] = Counter()
    firsts_by_line: list[list[float]] = [[] for _ in played.saved]
    aligned = _tcpwer_aligned(said, heard or [nothing_heard])

    def place(person: _Segment) -> tuple[int, int]:
        """The said word `person`'s place among the words said and among its parts, aligned in the order said."""
        said_word = person["said_word"]
        assert said_word is not None, "every said word has its place"
        parts[said_word] += 1
        return said_word, parts[said_word] - 1

    for person, voice in aligned:
        if voice is None:
            assert person is not None, "an alignment pairs at least one word"
            wrong[place(person)] = person, None
            words_said += 1
            wrong_words += 1
            continue
        if person is None:
            wrong_words += 1
            continue
        part = place(person)
        words_said += 1
        line = voice["line"]
        assert line is not None, "every heard word is of a Saved line"
        shown = voice["shown"]
        assert shown is not None, "every heard word was shown"
        if person["words"] != voice["words"]:
            wrong[part] = person, voice
            wrong_words += 1
        else:
            firsts_by_line[line].append(shown - person["said"][1])
    _, right_whoever, inserted = _tcorc_aligned(said, heard or [nothing_heard], clip)
    return ClipScore(
        words_said,
        wrong_words,
        tuple(_said_wrong(person, voice, right_whoever.get(part)) for part, (person, voice) in sorted(wrong.items())),
        tuple(tuple(firsts) for firsts in firsts_by_line),
        _who_is_who([speaker for _, speaker, _ in said_words], right_whoever),
        inserted,
    )


def _who_is_who(speakers: Sequence[str], right: Mapping[tuple[int, int], str]) -> tuple[SpeakerVoices, ...]:
    """Each of `speakers`, the speaker of each said word, matched to the voices `right` gives each said word's parts
    shown right under: a voice is the speaker's most of whose words it showed, the first said on a tie."""
    order = list(dict.fromkeys(speakers))
    shown = Counter((speakers[said_word], voice) for (said_word, _), voice in right.items())
    voices = {voice for _, voice in shown}
    most = {voice: min(order, key=lambda speaker: (-shown[speaker, voice], order.index(speaker))) for voice in voices}
    return tuple(
        SpeakerVoices(
            speaker,
            tuple(
                sorted(
                    (voice for voice in voices if most[voice] == speaker),
                    key=lambda voice: (-shown[speaker, voice], voice),
                )
            ),
            sum(count for (whose, _), count in shown.items() if whose == speaker),
        )
        for speaker in order
    )


def _said_wrong(person: "_Segment", voice: "_Segment | None", whoever: str | None) -> WrongWord:
    """The said word `person`, wrong as tcpWER aligned it to `voice`, and `whoever` the voice that showed it right with
    words free to be any voice's, or None."""
    start, end = person["said"]
    if whoever is not None:
        return WrongWord("speaker confusion", _turn(person), person["words"], start, end, person["words"], whoever)
    if voice is None:
        return WrongWord("deletion", _turn(person), person["words"], start, end, "", None)
    return WrongWord("substitution", _turn(person), person["words"], start, end, voice["words"], voice["speaker"])


def _turn(word: "_Segment") -> int:
    turn = word["turn"]
    assert turn is not None, "every said word has its Reference turn"
    return turn


def _nearest_turn(said: tuple[float, float], clip: Clip) -> int:
    start, end = said

    def apart(numbered: tuple[int, Any]) -> tuple[float, int]:
        number, turn = numbered
        return max(turn.start_s - end, start - turn.end_s, 0.0), number

    return min(enumerate(clip.reference), key=apart)[0]


def _first_showings(played: PlayedTable) -> dict[tuple[int, int], float]:
    """When each Saved line's word, by the line's place as saved and the word's in it, first showed on any Phone."""
    saved_of = {line.live_line: number for number, line in enumerate(played.saved)}
    shown_at: dict[tuple[int, int], float] = {}
    showings = sorted(
        (showing for name in played.shown for showing in _lines_shown_by(played, name)(played, name)),
        key=lambda showing: showing[0],
    )
    for at, lines in showings:
        for line, finals in lines:
            number = line.id if isinstance(line, LineSaved) else saved_of.get(line.id)
            # A Live line that ended with no word final is no Saved line's, so none of its words are kept.
            if number is None:
                continue
            words = [word.text for word in played.saved[number].words]
            final = [(number, place) for place in range(min(finals, len(words)))]
            may_change = [
                (number, place)
                for place, word in enumerate(_words_of(line)[finals:], start=finals)
                if place < len(words) and words[place] == word
            ]
            for word in (*final, *may_change):
                shown_at.setdefault(word, at)
    # shortcut: a reader of Bubbles can't always tell two lines alike apart, so such a line's words count as shown when
    # its Saved line first reached a Phone.
    reached: dict[tuple[int, int], float] = {}
    for name in played.shown:
        for received in played.received[name]:
            if isinstance(saved := received.message, LineSaved):
                for place in range(len(_words_of(saved))):
                    reached[saved.id, place] = min(received.at, reached.get((saved.id, place), received.at))
    for word, at in reached.items():
        shown_at.setdefault(word, at)
    assert len(shown_at) == sum(len(line.words) for line in played.saved), "playing a table shows every Saved line"
    return shown_at


# Each line whose words a Phone showed at one instant, with how many of them, from the first, it showed final.
type _LinesShown = tuple[float, list[tuple[LineSaved | LiveLine, int]]]


def _lines_shown_by(played: PlayedTable, phone: str) -> Callable[[PlayedTable, str], Iterator[_LinesShown]]:
    """How the reader of the Phone named `phone` read it: in its Bubbles, as heard, for a Phone reading a Source
    language, and otherwise in its lines."""
    return _in_bubbles if phone in played.as_heard else _in_lines


def _in_lines(played: PlayedTable, phone: str) -> Iterator[_LinesShown]:
    for showing in played.shown[phone]:
        yield (
            showing.at,
            [(line, len(_words_of(line) if isinstance(line, LineSaved) else line.final)) for line in showing.lines],
        )


def _in_bubbles(played: PlayedTable, phone: str) -> Iterator[_LinesShown]:
    """Each Bubble as heard the Phone named `phone` was sent, as it arrived, by the lines it showed."""
    for at, message, lines in _bubbles_split(played, phone):
        final = len(message.translated)
        showed: list[tuple[LineSaved | LiveLine, int]] = []
        for line, count in lines:
            showed.append((line, max(0, min(final - sum(each for _, each in showed), count))))
        yield at, showed


def _bubbles_split(
    played: PlayedTable, phone: str
) -> Iterator[tuple[float, Bubble, list[tuple[LineSaved | LiveLine, int]]]]:
    """Each Bubble the Phone named `phone` was sent, as it arrived: when, and its words split into the lines it was
    sent, with how many words each gives. A Bubble that can't be split into lines the Phone was sent is a bug."""
    # Every set of words each line was sent with, by its first word, with the line's key, and the line as last sent
    # with them and when, by the messages sent before; and, by its key, the Bubble that last showed each line.
    sent: dict[str, dict[tuple[_LineKey, tuple[str, ...]], tuple[int, LineSaved | LiveLine]]] = {}
    shown_in: dict[_LineKey, int] = {}
    # The Live lines that ended with no word final: each leaves its Bubble as it ends, so a later Bubble shows it only
    # as it was before, and it is the last tried.
    ended: set[_LineKey] = set()
    for number, received in enumerate(played.received[phone]):
        message = received.message
        if isinstance(message, LineSaved | LiveLine) and (words := tuple(_words_of(message))):
            sent.setdefault(words[0], {})[_line_key(message), words] = number, message
        if isinstance(message, LiveLineEnded):
            ended.add(message.id)
        if not isinstance(message, Bubble):
            continue
        lines = _split_into_lines((*message.translated, *message.spoken), sent, shown_in, ended, message.id)
        assert lines is not None, f"a Bubble as heard shows its lines' words one after another: {message}"
        for line, _ in lines:
            shown_in[_line_key(line)] = message.id
        yield received.at, message, lines


def _split_into_lines(
    words: Sequence[str],
    sent: Mapping[str, Mapping[tuple[_LineKey, tuple[str, ...]], tuple[int, LineSaved | LiveLine]]],
    shown_in: Mapping[_LineKey, int],
    ended: Set[_LineKey],
    bubble: int,
) -> list[tuple[LineSaved | LiveLine, int]] | None:
    """`words`, the Bubble `bubble`'s, as lines `sent`, each once, with how many words each gives, or None when they
    can't be. Of lines alike, those last shown in this Bubble come first, and a Live line that `ended` last."""

    def fits_at(at: int, said: tuple[str, ...]) -> bool:
        return tuple(words[at : at + len(said)]) == said

    # Whether the words from each place on can be lines one after another at all, were each line allowed more than
    # once: a line is tried only where the words after it can.
    can_end = [False] * len(words) + [True]
    for at in reversed(range(len(words))):
        can_end[at] = any(can_end[at + len(said)] for _, said in sent.get(words[at], {}) if fits_at(at, said))
    # Lines alike split the rest of the words alike, so each place is tried once per count of each kind used; else a
    # Bubble where many lines start alike is split by trying every order of those lines.
    kind_of: dict[_LineKey, frozenset[tuple[str, ...]]] = {}
    for at in range(len(words)):
        for key, said in sent.get(words[at], {}):
            if fits_at(at, said) and can_end[at + len(said)]:
                kind_of[key] = kind_of.get(key, frozenset()) | {said}
    failed: set[tuple[int, frozenset[tuple[frozenset[tuple[str, ...]], int]]]] = set()

    def rank(key: _LineKey, when: int) -> tuple[int, int]:
        shown = shown_in.get(key)
        return (3 if key in ended else 0 if shown == bubble else 1 if shown is None else 2), -when

    def split(at: int, used: frozenset[_LineKey]) -> list[tuple[LineSaved | LiveLine, int]] | None:
        if at == len(words):
            return []
        tried = (at, frozenset(Counter(kind_of[key] for key in used).items()))
        if tried in failed:
            return None
        fitting = sorted(
            (
                (rank(key, when), key, line, len(said))
                for (key, said), (when, line) in sent.get(words[at], {}).items()
                if key not in used and fits_at(at, said) and can_end[at + len(said)]
            ),
            key=lambda fits: fits[0],
        )
        for _, key, line, count in fitting:
            rest = split(at + count, used | {key})
            if rest is not None:
                return [(line, count), *rest]
        failed.add(tried)
        return None

    return split(0, frozenset())


def _line_key(line: LineSaved | LiveLine) -> _LineKey:
    return line.live_line if isinstance(line, LineSaved) else line.id


def _words_of(line: LineSaved | LiveLine) -> tuple[str, ...]:
    return (*line.final, *line.provisional) if isinstance(line, LiveLine) else line.words


# MeetEval's meeteval.wer.tcpwer for one session, from its own public parts and settings, without its refusal past 20
# speakers, which a split Transcript or a Clip of many speakers passes.


def _tcpwer_aligned(said: list["_Segment"], heard: list["_Segment"]) -> list[tuple[Any, Any]]:
    """Each said word with the heard word tcpWER matched it to, either None when it found none, over every pair of a
    person and the voice paired with them."""
    keys = ("start_time", "end_time", "words", "speaker", "said", "shown", "turn", "line", "said_word")
    people, voices, _, _ = preprocess(
        SegLST(said),
        SegLST(heard),
        keep_keys=keys,
        remove_empty_segments=False,
        reference_sort="segment",
        hypothesis_sort="segment",
        collar=COLLAR_SECONDS,
        reference_pseudo_word_level_timing="character_based",
        hypothesis_pseudo_word_level_timing="character_based_points",
        segment_representation="word",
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


def _aligned(said: SegLST, heard: SegLST) -> list[tuple[Any, Any]]:
    said, heard = said.filter(lambda word: word["words"]), heard.filter(lambda word: word["words"])
    counted = time_constrained_levenshtein_distance_with_alignment(
        said.T["words"], heard.T["words"], said.T["start_time", "end_time"], heard.T["start_time", "end_time"]
    )
    people, voices = list(said), list(heard)
    return [
        (None if person is None else people[person], None if voice is None else voices[voice])
        for person, voice in counted["alignment"]
    ]


def _tcorc_aligned(
    said: list["_Segment"], heard: list["_Segment"], clip: Clip
) -> tuple[list[int], dict[tuple[int, int], str], int]:
    """Greedy tcORC-WER over one session, each said word free to go to any voice: the turn of each wrong word it counts,
    an extra word's the turn nearest it in time; the voice of each said word's part it counts right; its extra words."""
    keys = ("words", "segment_index", "speaker", "start_time", "end_time", "said", "turn", "said_word", "line")
    words, streams, _, _ = preprocess(
        SegLST(said),
        SegLST(heard),
        keep_keys=keys,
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
    grouped = streams.groupby("speaker")
    # Each said word's parts, timed, with its turn, and each voice's heard words, timed, with when each was said.
    # Zipped as MeetEval zips them, not strictly: an empty segment's words and times can differ in length.
    said_words = [
        [
            (*timed, (word["said_word"], part))
            for part, timed in enumerate(
                zip(word["words"], word["start_time"], word["end_time"], repeat(word["turn"]), strict=False)
            )
        ]
        for word in words
    ]
    heard_words = [
        [
            timed
            for word in stream
            for timed in zip(
                word["words"],
                word["start_time"],
                word["end_time"],
                repeat(word["said"]),
                repeat(word["line"]),
                strict=False,
            )
        ]
        for stream in grouped.values()
    ]
    errors, assignment = greedy_time_constrained_combination_matching(
        [[timed[:3] for timed in word] for word in said_words],
        [[timed[:3] for timed in stream] for stream in heard_words],
        initial_assignment=initialize_assignment(words, grouped, initialization="tcp"),
    )
    wrong: list[int] = []
    right: dict[tuple[int, int], str] = {}
    inserted = 0
    # MeetEval numbers the voices, so each is named again by a Saved line of its.
    voice_of = {word["line"]: word["speaker"] for word in heard}
    for number, stream in enumerate(heard_words):
        given = [timed for word, to in zip(said_words, assignment, strict=True) if to == number for timed in word]
        counted = time_constrained_levenshtein_distance_with_alignment(
            [timed[0] for timed in given],
            [timed[0] for timed in stream],
            [timed[1:3] for timed in given],
            [timed[1:3] for timed in stream],
        )
        for person, voice in counted["alignment"]:
            if person is None:
                wrong.append(_nearest_turn(stream[voice][3], clip))
                inserted += 1
            elif voice is None or given[person][0] != stream[voice][0]:
                wrong.append(given[person][3])
            else:
                right[given[person][4]] = voice_of[stream[voice][4]]
    assert len(wrong) == errors, "greedy tcORC-WER's alignments count its wrong words"
    return wrong, right, inserted


class _ScoredWord(NamedTuple):
    speaker: str
    text: str
    start: float
    end: float
    shown: float | None = None
    turn: int | None = None
    line: int | None = None
    said_word: int | None = None


class _Segment(TypedDict):
    """One word as MeetEval takes it, in its own keys, and as it hands it back: `said` and `shown` keep when it was said
    and first appeared, `turn` its Reference turn or `line` its Saved line, and `said_word` a said word's place among
    them."""

    session_id: str
    speaker: str
    words: str
    start_time: float
    end_time: float
    said: tuple[float, float]
    shown: float | None
    turn: int | None
    line: int | None
    said_word: int | None


def _segments(words: Iterable[_ScoredWord], language: str) -> list[_Segment]:
    """Each of `words` with text left once cleaned up, its text the units `language` is scored in."""
    return [
        _Segment(
            session_id=_SESSION,
            speaker=word.speaker,
            words=cleaned,
            start_time=word.start,
            end_time=word.end,
            said=(word.start, word.end),
            shown=word.shown,
            turn=word.turn,
            line=word.line,
            said_word=word.said_word,
        )
        for word in words
        if (cleaned := scored_text(word.text, language))
    ]


# Kept, as the word scorer's fit cleans each spelling again at every spot it is heard at.
@functools.cache
def scored_text(text: str, language: str) -> str:
    """`text`, written in `language`, as it is scored: cleaned up, each scoring unit, a word or a character, one
    space-separated word of it, as MeetEval scores them; "" if nothing is left."""
    return " ".join(languages.scoring_units(text, language))
