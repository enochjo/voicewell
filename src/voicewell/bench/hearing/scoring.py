"""Scores one played Test clip whole against its Answer key, then sorts what it found by Answer key turn."""

import itertools
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence, Set
from dataclasses import dataclass, field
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
from voicewell.bench.hearing.clip_set import TestClip
from voicewell.bench.watching_file import SpeakerVoices, WrongWord
from voicewell.phone_link import ShownWord
from voicewell.played_table import Bubble, LineSaved, LiveLine, LiveLineEnded, PlayedTable, Shown

# A word counts as right only if the Transcript places it within this many seconds of when it was said: CHiME-8's
# tolerance, set by the decision "Words are scored by tcpWER".
_COLLAR_SECONDS = 5.0

# MeetEval scores sessions; each Test clip is scored alone, as one.
_SESSION = "test clip"

# A line a Phone was sent, by the id of its Live line, as Bubbles hold each line: a Saved line is its Live line's.
type _LineKey = int


@dataclass(frozen=True)
class TurnScore:
    """What scoring the whole clip found of one Answer key turn, its words counted after the clean-up: a "word" is a
    unit its language is scored in, a word, or a visible character with a borrowed word whole. Words go to the
    turn they were said in, or an extra word to the turn nearest it in time; a shown line to the turn most of its
    matched words came from, or else nearest it in time. Seconds are in no particular order."""

    # Whether it is a short reply, and the words said in it.
    short_reply: bool
    words_said: int
    # The wrong words tcpWER counts, by kind, and as counted again with words free to be any voice's (greedy
    # tcORC-WER), which can come out a little above the exact count, never below.
    wrong_words: int
    missed_words: int
    extra_words: int
    misheard_words: int
    misheard_as_heard_words: int
    wrong_words_whoever_said_them: int
    # Extra words the Transcript kept more than once, said then.
    overheard_copy_words: int
    # How long after its right words were said Phones showed them, first and final.
    firsts: tuple[float, ...]
    finals: tuple[float, ...]
    guessed_words: int
    guessed_right_words: int
    # The Saved lines sorted to it, their words and their visible characters.
    saved_lines: int
    saved_words: int
    saved_characters: int
    # By Phone, the visible characters of the shown words its reader lost, and the shown lines' voice changes, of the
    # lines sorted to it.
    erased_characters: Mapping[str, int]
    voice_changes: Mapping[str, int]
    # From each of its lines first shown on a Phone to that line's voice changes there.
    voice_change_waits: tuple[float, ...]
    # Each renaming by a join of a Saved line sorted to it: its words, and how long after the line's last word.
    renamed_words: tuple[int, ...]
    renaming_waits: tuple[float, ...]
    # Who said it, and how many of its words were shown right under each voice, counted with words free to be any
    # voice's.
    speaker: str
    shown_under: Mapping[str, int]


@dataclass(frozen=True)
class ClipScore:
    """One Test clip scored whole, and the same by Answer key turn, in its order: the turns add up to the whole. Its
    said words shown wrong are each kept too, in the order said: as tcpWER counts them, missed or misheard, unless
    counted right with words free to be any voice's, then shown as another person's; who is who, so counted; and
    each Saved line's First shown waits, of its words shown right, by its place as saved."""

    words_said: int
    wrong_words: int
    turns: tuple[TurnScore, ...]
    said_wrong: tuple[WrongWord, ...]
    firsts_by_line: tuple[tuple[float, ...], ...]
    who_is_who: tuple[SpeakerVoices, ...]


@dataclass
class _Counts:
    """One turn's counts as scoring builds them."""

    words_said: int = 0
    wrong_words: int = 0
    missed_words: int = 0
    extra_words: int = 0
    misheard_words: int = 0
    misheard_as_heard_words: int = 0
    wrong_words_whoever_said_them: int = 0
    overheard_copy_words: int = 0
    firsts: list[float] = field(default_factory=list)
    finals: list[float] = field(default_factory=list)
    guessed_words: int = 0
    guessed_right_words: int = 0
    saved_lines: int = 0
    saved_words: int = 0
    saved_characters: int = 0
    erased_characters: Counter[str] = field(default_factory=Counter)
    voice_changes: Counter[str] = field(default_factory=Counter)
    voice_change_waits: list[float] = field(default_factory=list)
    renamed_words: list[int] = field(default_factory=list)
    renaming_waits: list[float] = field(default_factory=list)


def score(played: PlayedTable, clip: TestClip, spoken: str) -> ClipScore:
    """`clip`, said in `spoken`, as `played`, read as heard, scored by one tcpWER alignment (tcpCER in a language scored
    in characters); an extra word goes to the nearest turn in time. An Answer key with no words left is a bug."""
    turns = clip.answer_key
    # Cleaned word by word, unlike CHiME-8's line by line, since both sides here time every word: each keeps its own
    # timing rather than one spread evenly over a line up to 20 s long. Only clean-ups that join words differ.
    said_words = [(number, turn.speaker, word) for number, turn in enumerate(turns) for word in turn.words]
    said = _segments(
        (
            _Spoken(speaker, word.text, word.start_s, word.end_s, turn=number, said_word=place)
            for place, (number, speaker, word) in enumerate(said_words)
        ),
        spoken,
    )
    shown_at, final_at = _first_showings(played)
    # A Saved line's id is its place as saved.
    in_order = sorted(enumerate(played.saved), key=lambda numbered: numbered[1].words[0].start)
    heard = _segments(
        (
            _Spoken(
                f"voice {line.voice}",
                word.text if word.kind != "drowned" else "",
                word.start,
                word.end,
                (shown_at[number, place], final_at[number, place]),
                line=number,
                guessed=word.kind == "guessed",
            )
            for number, line in in_order
            for place, word in enumerate(line.words)
        ),
        spoken,
    )
    assert said, "an Answer key always has words"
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
        guessed=False,
        said_word=None,
    )
    counts = [_Counts() for _ in turns]
    # Each said word tcpWER counts wrong, by its place among the words said and among its own parts once cleaned up.
    wrong: dict[tuple[int, int], tuple[_Segment, _Segment | None]] = {}
    parts: Counter[int] = Counter()
    # The turns each Saved line's matched words came from.
    matched: list[Counter[int]] = [Counter() for _ in played.saved]
    firsts_by_line: list[list[float]] = [[] for _ in played.saved]
    aligned = _tcpwer_aligned(said, heard or [nothing_heard])

    # A word as cleaned up holds one unit, or, in a language scored in characters, all its characters.
    units_of = str.split if languages.scoring_unit(spoken) is languages.ScoredIn.CHARACTERS else lambda words: [words]

    def the_same_word_then(one: _Segment, other: _Segment) -> bool:
        """Whether the scored unit `one` is in the word `other`, as cleaned up, and both were said at once."""
        return bool(
            one["words"] in units_of(other["words"])
            and one["said"][0] < other["said"][1]
            and other["said"][0] < one["said"][1]
        )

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
            turn = counts[_turn(person)]
            turn.words_said += 1
            turn.wrong_words += 1
            turn.missed_words += 1
            continue
        if person is None:
            turn = counts[_nearest_turn(voice["said"], clip)]
            turn.wrong_words += 1
            turn.extra_words += 1
            turn.guessed_words += voice["guessed"]
            # An Overheard copy: said then, and kept more than once then by the Transcript.
            if any(the_same_word_then(voice, word) for word in said) and (
                sum(the_same_word_then(voice, other) for other in heard) > 1
            ):
                turn.overheard_copy_words += 1
            continue
        number = _turn(person)
        part = place(person)
        turn = counts[number]
        turn.words_said += 1
        turn.guessed_words += voice["guessed"]
        line = voice["line"]
        assert line is not None, "every heard word is of a Saved line"
        matched[line][number] += 1
        shown = voice["shown"]
        assert shown is not None, "every heard word was shown"
        if person["words"] != voice["words"]:
            wrong[part] = person, voice
            turn.wrong_words += 1
            turn.misheard_words += 1
            turn.misheard_as_heard_words += not voice["guessed"]
        else:
            turn.guessed_right_words += voice["guessed"]
            turn.firsts.append(shown[0] - person["said"][1])
            firsts_by_line[line].append(shown[0] - person["said"][1])
            turn.finals.append(shown[1] - person["said"][1])
    wrong_whoever, right_whoever = _tcorc_aligned(said, heard or [nothing_heard], clip)
    for number in wrong_whoever:
        counts[number].wrong_words_whoever_said_them += 1
    shown_under = [Counter[str]() for _ in turns]
    for (said_word, _), voice in right_whoever.items():
        shown_under[said_words[said_word][0]][voice] += 1
    _sort_lines(played, clip, matched, counts)
    return ClipScore(
        sum(turn.words_said for turn in counts),
        sum(turn.wrong_words for turn in counts),
        tuple(
            TurnScore(
                short_reply=turn.short_reply,
                words_said=counted.words_said,
                wrong_words=counted.wrong_words,
                missed_words=counted.missed_words,
                extra_words=counted.extra_words,
                misheard_words=counted.misheard_words,
                misheard_as_heard_words=counted.misheard_as_heard_words,
                wrong_words_whoever_said_them=counted.wrong_words_whoever_said_them,
                overheard_copy_words=counted.overheard_copy_words,
                firsts=tuple(counted.firsts),
                finals=tuple(counted.finals),
                guessed_words=counted.guessed_words,
                guessed_right_words=counted.guessed_right_words,
                saved_lines=counted.saved_lines,
                saved_words=counted.saved_words,
                saved_characters=counted.saved_characters,
                erased_characters=dict(counted.erased_characters),
                voice_changes=dict(counted.voice_changes),
                voice_change_waits=tuple(counted.voice_change_waits),
                renamed_words=tuple(counted.renamed_words),
                renaming_waits=tuple(counted.renaming_waits),
                speaker=turn.speaker,
                shown_under=dict(under),
            )
            for turn, counted, under in zip(turns, counts, shown_under, strict=True)
        ),
        tuple(_said_wrong(person, voice, right_whoever.get(part)) for part, (person, voice) in sorted(wrong.items())),
        tuple(tuple(firsts) for firsts in firsts_by_line),
        _who_is_who([speaker for _, speaker, _ in said_words], right_whoever),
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
        return WrongWord("wrong person", _turn(person), person["words"], start, end, person["words"], whoever)
    if voice is None:
        return WrongWord("missed", _turn(person), person["words"], start, end, "", None)
    return WrongWord("misheard", _turn(person), person["words"], start, end, voice["words"], voice["speaker"])


def _sort_lines(
    played: PlayedTable, clip: TestClip, matched: Sequence[Counter[int]], counts: Sequence[_Counts]
) -> None:
    """Counts each shown line's Saved words and characters, erased characters, voice changes and renamings to the turn
    it is sorted to."""
    turn_of_saved = [
        min(found, key=lambda turn: (-found[turn], turn))
        if found
        else _nearest_turn((line.words[0].start, line.words[-1].end), clip)
        for line, found in zip(played.saved, matched, strict=True)
    ]
    saved_of = {line.live_line: number for number, line in enumerate(played.saved)}
    for number, line in enumerate(played.saved):
        counts[turn_of_saved[number]].saved_lines += 1
        counts[turn_of_saved[number]].saved_words += len(line.words)
        counts[turn_of_saved[number]].saved_characters += sum(
            languages.visible_characters(word.text) for word in line.words
        )
    for renamed in played.renamed:
        turn = counts[turn_of_saved[saved_of[renamed.line.live_line]]]
        turn.renamed_words.append(len(renamed.line.words))
        turn.renaming_waits.append(renamed.at - renamed.line.words[-1].end)
    # A Live line that ended with no word final is no Saved line's, so goes by when it was said.
    said_at = {
        _line_key(received.message): received.message.said_at
        for record in played.received.values()
        for received in record
        if isinstance(received.message, LineSaved | LiveLine)
    }
    turn_of_line = {
        key: turn_of_saved[saved_of[key]] if key in saved_of else _nearest_turn((at, at), clip)
        for key, at in said_at.items()
    }
    for phone, record in played.shown.items():
        for word, key in _erased_by_line(played, phone):
            counts[turn_of_line[key]].erased_characters[phone] += languages.visible_characters(word.text)
        for changed, waited in _voice_changes(record):
            turn = counts[turn_of_saved[changed]]
            turn.voice_changes[phone] += 1
            turn.voice_change_waits.append(waited)


def _turn(word: "_Segment") -> int:
    turn = word["turn"]
    assert turn is not None, "every said word has its Answer key turn"
    return turn


def _nearest_turn(said: tuple[float, float], clip: TestClip) -> int:
    start, end = said

    def apart(numbered: tuple[int, Any]) -> tuple[float, int]:
        number, turn = numbered
        return max(turn.start_s - end, start - turn.end_s, 0.0), number

    return min(enumerate(clip.answer_key), key=apart)[0]


def _voice_changes(record: Sequence[Shown]) -> Iterator[tuple[int, float]]:
    """Each change of a shown Saved line's voice on one Phone: the line, and how long after it was first shown."""
    first_at: dict[int, float] = {}
    voice_of: dict[int, int] = {}
    for showing in record:
        for line in showing.lines:
            if not isinstance(line, LineSaved):
                continue
            first_at.setdefault(line.id, showing.at)
            if voice_of.setdefault(line.id, line.voice) != line.voice:
                voice_of[line.id] = line.voice
                yield line.id, showing.at - first_at[line.id]


def _erased_by_line(played: PlayedTable, phone: str) -> list[tuple[ShownWord, _LineKey]]:
    """Each shown word the reader of the Phone named `phone` lost, with its line: from one showing to the next, those
    left out of the most words kept in order."""
    read = _read_bubbles(played, phone) if phone in played.as_heard else _read_lines(played, phone)
    return [lost for before, now in itertools.pairwise(read) for lost in _lost(before, now)]


# The words a reader read in one showing, in order, each with its line.
type _Read = tuple[tuple[ShownWord, _LineKey], ...]


def _read_lines(played: PlayedTable, phone: str) -> Iterator[_Read]:
    for showing in played.shown[phone]:
        yield tuple((word, _line_key(line)) for line in showing.lines for word in _words_of(line))


def _read_bubbles(played: PlayedTable, phone: str) -> Iterator[_Read]:
    """Each Bubble shown split into its lines as it was when it arrived."""
    split: dict[Bubble, list[tuple[LineSaved | LiveLine, int]]] = {}
    arrived = iter(_bubbles_split(played, phone))
    waiting = next(arrived, None)
    for showing in played.shown[phone]:
        while waiting is not None and waiting[0] <= showing.at:
            split[waiting[1]] = waiting[2]
            waiting = next(arrived, None)
        read: list[tuple[ShownWord, _LineKey]] = []
        for bubble in showing.bubbles:
            words = iter((*bubble.translated, *bubble.spoken))
            for line, count in split[bubble]:
                read += [(next(words), _line_key(line)) for _ in range(count)]
        yield tuple(read)


def _lost(before: _Read, now: _Read) -> list[tuple[ShownWord, _LineKey]]:
    """The words of `before`, each with its line, left out of the longest run kept in order in `now`, counting a "…"
    that gave way to its Guessed word as kept."""
    start = 0
    while start < min(len(before), len(now)) and _kept(before[start][0], now[start][0]):
        start += 1
    end = 0
    while end < min(len(before), len(now)) - start and _kept(before[-1 - end][0], now[-1 - end][0]):
        end += 1
    one, other = before[start : len(before) - end], now[start : len(now) - end]
    if not one:
        return []
    # The most kept in order of `one` from each place with `other` from each place.
    most = [[0] * (len(other) + 1) for _ in range(len(one) + 1)]
    for row in reversed(range(len(one))):
        for column in reversed(range(len(other))):
            most[row][column] = (
                most[row + 1][column + 1] + 1
                if _kept(one[row][0], other[column][0])
                else max(most[row + 1][column], most[row][column + 1])
            )
    lost = []
    row = column = 0
    while row < len(one):
        if column < len(other) and _kept(one[row][0], other[column][0]):
            row, column = row + 1, column + 1
        elif column < len(other) and most[row][column + 1] >= most[row + 1][column]:
            column += 1
        else:
            lost.append(one[row])
            row += 1
    return lost


def _kept(before: ShownWord, now: ShownWord) -> bool:
    """Whether the word shown `before` is still shown as `now`: as itself, or as a "…" giving way to its Guessed word,
    which takes nothing back; a Guessed word taken back is."""
    return before == now or (before.kind == "drowned" and now.kind == "guessed")


def _first_showings(played: PlayedTable) -> tuple[dict[tuple[int, int], float], dict[tuple[int, int], float]]:
    saved_of = {line.live_line: number for number, line in enumerate(played.saved)}
    shown_at: dict[tuple[int, int], float] = {}
    final_at: dict[tuple[int, int], float] = {}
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
                if place < len(words) and words[place] == word.text
            ]
            for word in final:
                final_at.setdefault(word, at)
            for word in (*final, *may_change):
                shown_at.setdefault(word, at)
    # shortcut: a reader of Bubbles can't always tell two lines alike apart, so such a line's words count as final when
    # its Saved line first reached a Phone. Upgrade if a reading's Final moves on it.
    reached: dict[tuple[int, int], float] = {}
    for name in played.shown:
        for received in played.received[name]:
            if isinstance(saved := received.message, LineSaved):
                for place in range(len(_words_of(saved))):
                    reached[saved.id, place] = min(received.at, reached.get((saved.id, place), received.at))
    for word, at in reached.items():
        final_at.setdefault(word, at)
        shown_at.setdefault(word, at)
    assert len(final_at) == sum(len(line.words) for line in played.saved), "playing a table shows every Saved line"
    return shown_at, final_at


# Each line whose words a Phone showed at one instant, with how many of them, from the first, it showed final.
type _LinesShown = tuple[float, list[tuple[LineSaved | LiveLine, int]]]


def _lines_shown_by(played: PlayedTable, phone: str) -> Callable[[PlayedTable, str], Iterator[_LinesShown]]:
    """How the reader of the Phone named `phone` read it: in its Bubbles, as heard, for a Phone reading a Spoken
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
    sent: dict[ShownWord, dict[tuple[_LineKey, tuple[ShownWord, ...]], tuple[int, LineSaved | LiveLine]]] = {}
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
    words: Sequence[ShownWord],
    sent: Mapping[ShownWord, Mapping[tuple[_LineKey, tuple[ShownWord, ...]], tuple[int, LineSaved | LiveLine]]],
    shown_in: Mapping[_LineKey, int],
    ended: Set[_LineKey],
    bubble: int,
) -> list[tuple[LineSaved | LiveLine, int]] | None:
    """`words`, the Bubble `bubble`'s, as lines `sent`, each once, with how many words each gives, or None when they
    can't be. Of lines alike, those last shown in this Bubble come first, and a Live line that `ended` last."""

    def fits_at(at: int, said: tuple[ShownWord, ...]) -> bool:
        return tuple(words[at : at + len(said)]) == said

    # Whether the words from each place on can be lines one after another at all, were each line allowed more than
    # once: a line is tried only where the words after it can.
    can_end = [False] * len(words) + [True]
    for at in reversed(range(len(words))):
        can_end[at] = any(can_end[at + len(said)] for _, said in sent.get(words[at], {}) if fits_at(at, said))
    # Lines alike split the rest of the words alike, so each place is tried once per count of each kind used; else a
    # Bubble where many lines start alike, as runs of "…" do, is split by trying every order of those lines.
    kind_of: dict[_LineKey, frozenset[tuple[ShownWord, ...]]] = {}
    for at in range(len(words)):
        for key, said in sent.get(words[at], {}):
            if fits_at(at, said) and can_end[at + len(said)]:
                kind_of[key] = kind_of.get(key, frozenset()) | {said}
    failed: set[tuple[int, frozenset[tuple[frozenset[tuple[ShownWord, ...]], int]]]] = set()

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


def _words_of(line: LineSaved | LiveLine) -> tuple[ShownWord, ...]:
    return (*line.final, *line.provisional) if isinstance(line, LiveLine) else line.words


# MeetEval's meeteval.wer.tcpwer for one session, from its own public parts and settings, without its refusal past 20
# speakers, which a split Transcript or the Big table passes.


def _tcpwer_aligned(said: list["_Segment"], heard: list["_Segment"]) -> list[tuple[Any, Any]]:
    """Each said word with the heard word tcpWER matched it to, either None when it found none, over every pair of a
    person and the voice paired with them."""
    keys = ("start_time", "end_time", "words", "speaker", "said", "shown", "turn", "line", "guessed", "said_word")
    people, voices, _, _ = preprocess(
        SegLST(said),
        SegLST(heard),
        keep_keys=keys,
        remove_empty_segments=False,
        reference_sort="segment",
        hypothesis_sort="segment",
        collar=_COLLAR_SECONDS,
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
    said: list["_Segment"], heard: list["_Segment"], clip: TestClip
) -> tuple[list[int], dict[tuple[int, int], str]]:
    """Greedy tcORC-WER over one session, each said word free to go to any voice: the turn of each wrong word it counts,
    an extra word's the turn nearest it in time; and the voice of each said word's part it counts right."""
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
        collar=_COLLAR_SECONDS,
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
            elif voice is None or given[person][0] != stream[voice][0]:
                wrong.append(given[person][3])
            else:
                right[given[person][4]] = voice_of[stream[voice][4]]
    assert len(wrong) == errors, "greedy tcORC-WER's alignments count its wrong words"
    return wrong, right


class _Spoken(NamedTuple):
    speaker: str
    text: str
    start: float
    end: float
    shown: tuple[float, float] | None = None
    turn: int | None = None
    line: int | None = None
    guessed: bool = False
    said_word: int | None = None


class _Segment(TypedDict):
    """One word as MeetEval takes it, in its own keys, and as it hands it back: `said` and `shown` keep when it was said
    and first and finally shown, `turn` its Answer key turn or `line` its Saved line, `guessed` whether it is a
    Guessed word, and `said_word` a said word's place among them."""

    session_id: str
    speaker: str
    words: str
    start_time: float
    end_time: float
    said: tuple[float, float]
    shown: tuple[float, float] | None
    turn: int | None
    line: int | None
    guessed: bool
    said_word: int | None


def _segments(words: Iterable[_Spoken], spoken: str) -> list[_Segment]:
    """Each of `words` with text left once cleaned up, its text the units `spoken` is scored in."""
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
            guessed=word.guessed,
            said_word=word.said_word,
        )
        for word in words
        # MeetEval scores space-separated words, so each scoring unit, a word or a character, is one of them.
        if (cleaned := " ".join(languages.scoring_units(word.text, spoken)))
    ]
