"""Scores one played Test clip against its Answer key (ADRs 142 and 143), and a translated clip for its reader
(spec #470)."""

import itertools
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence, Set
from dataclasses import dataclass
from typing import Any, NamedTuple, TypedDict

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

# CHiME-8's own clean-up, from chime-utils pinned at commit 1528824 (pyproject.toml).
from chime_utils.text_norm.whisper_like import EnglishTextNormalizer

from voicewell.bench.clip_set import SHORT_REPLY_SECONDS, TestClip
from voicewell.bubbles import SENTENCE_ENDS
from voicewell.phone_link import ShownWord
from voicewell.played_table import Bubble, LineSaved, LiveLine, LiveLineEnded, PlayedTable, Shown

__all__ = ["ClipScore", "NamedWords", "ReaderScore", "score", "scored_for_the_reader"]

# A word counts as right only if the Transcript places it within this many seconds of when it was said (ADR 142).
COLLAR_SECONDS = 5.0

# MeetEval scores sessions; each Test clip is scored alone, as one.
SESSION = "test clip"

_clean_up = EnglishTextNormalizer()


@dataclass(frozen=True)
class NamedWords:
    """One person's words in a Test clip's Saved lines, counted for Named right and Named wrong (ADR 144)."""

    words: int
    named_right: int
    named_wrong: int


@dataclass(frozen=True)
class _ShownAfter:
    """How long after words were said Phones showed them, first and final, each in seconds and in no particular order,
    and how many shown words a reader lost against the words final at the end (ADR 143)."""

    firsts: tuple[float, ...]
    finals: tuple[float, ...]
    erased_words: int
    final_words: int

    @property
    def first_shown_typical_s(self) -> float | None:
        return float(np.median(self.firsts)) if self.firsts else None

    @property
    def first_shown_slowest_s(self) -> float | None:
        return float(np.percentile(self.firsts, 90)) if self.firsts else None

    @property
    def final_typical_s(self) -> float | None:
        return float(np.median(self.finals)) if self.finals else None

    @property
    def final_slowest_s(self) -> float | None:
        return float(np.percentile(self.finals, 90)) if self.finals else None

    @property
    def erasure(self) -> float | None:
        return self.erased_words / self.final_words if self.final_words else None


@dataclass(frozen=True)
class ClipScore(_ShownAfter):
    """One Test clip's score, its words counted after the clean-up (ADRs 142 and 143); its final words are its saved
    words."""

    words_said: int
    wrong_words: int
    wrong_words_whoever_said_them: int
    missed_words: int
    extra_words: int
    misheard_words: int
    overheard_copy_words: int
    short_replies: int
    short_replies_credited: int
    voice_changes: int
    saved_lines: int
    last_voice_change_s: float | None
    corrected_lines: int
    corrected_words: int
    correction_waits: tuple[float, ...]
    names: Mapping[str, NamedWords]
    guessed_words: int
    guessed_right_words: int
    misheard_as_heard_words: int

    @property
    def tcpwer(self) -> float:
        return self.wrong_words / self.words_said

    @property
    def greedy_tcorc_wer(self) -> float:
        """Can come out a little above the exact tcORC-WER, never below (ADR 142)."""
        return self.wrong_words_whoever_said_them / self.words_said

    @property
    def wrong_person(self) -> float:
        return self.tcpwer - self.greedy_tcorc_wer

    @property
    def missed(self) -> float:
        return self.missed_words / self.words_said

    @property
    def extra(self) -> float:
        return self.extra_words / self.words_said

    @property
    def misheard(self) -> float:
        return self.misheard_words / self.words_said

    @property
    def overheard_copies(self) -> float:
        return self.overheard_copy_words / self.words_said

    @property
    def short_reply_credit(self) -> float | None:
        return self.short_replies_credited / self.short_replies if self.short_replies else None

    @property
    def voice_changes_per_100_lines(self) -> float | None:
        return 100 * self.voice_changes / self.saved_lines if self.saved_lines else None

    @property
    def corrected_lines_per_100_lines(self) -> float | None:
        return 100 * self.corrected_lines / self.saved_lines if self.saved_lines else None

    @property
    def corrected_words_per_100_words(self) -> float | None:
        return 100 * self.corrected_words / self.final_words if self.final_words else None

    @property
    def correction_typical_s(self) -> float | None:
        return float(np.median(self.correction_waits)) if self.correction_waits else None

    @property
    def correction_slowest_s(self) -> float | None:
        return max(self.correction_waits, default=None)

    @property
    def guessed_right(self) -> float | None:
        """Of the Guessed words, those right (spec #709): the word said there, by the person whose voice they show in."""
        return self.guessed_right_words / self.guessed_words if self.guessed_words else None

    @property
    def guessed_wrong_words(self) -> int:
        """The Guessed words not right: another word said there, or nothing said there."""
        return self.guessed_words - self.guessed_right_words

    @property
    def guessed_wrong(self) -> float:
        """The Guessed words not right, for each word said."""
        return self.guessed_wrong_words / self.words_said

    @property
    def misheard_as_heard(self) -> float:
        """The misheard words shown as heard, not guessed, for each word said: a wrong word shown as sure."""
        return self.misheard_as_heard_words / self.words_said


@dataclass(frozen=True)
class ReaderScore(_ShownAfter):
    """What a translated Test clip's reader saw of its translated words, grey spoken words left out (spec #470); its
    final words are the translated words shown at the end."""


def scored_for_the_reader(played: PlayedTable) -> ReaderScore:
    """Each translated word is timed against the spoken word at its place in its sentence, as Average
    Lagging does (ADR 143). A Bubble whose translated and spoken sentences don't pair up is timed as one sentence; its
    spoken words are the Saved lines of the Live lines it showed in grey."""
    records = list(played.shown.values())
    spoken = _spoken_in_bubbles(played)
    last = max((record[-1] for record in records), key=lambda shown: shown.at)
    ending = {bubble.id: bubble.translated for bubble in last.bubbles}
    firsts: list[float] = []
    finals: list[float] = []
    for bubble, translated in ending.items():
        said = spoken.get(bubble, [])
        if not said:
            continue
        for place, said_by in enumerate(_said_by(translated, said)):
            firsts.append(_first_shown_at(records, bubble, place) - said_by)
            finals.append(_settled_at(records, bubble, place, translated[place]) - said_by)
    return ReaderScore(
        firsts=tuple(firsts),
        finals=tuple(finals),
        erased_words=max((_lost_by_a_reader(record, _translated_read) for record in records), default=0),
        final_words=sum(len(words) for words in ending.values()),
    )


def _said_by(translated: Sequence[ShownWord], said: Sequence[tuple[str, float]]) -> list[float]:
    translated_sentences = _sentences(translated, lambda word: word.text)
    said_sentences = _sentences(said, lambda word: word[0])
    if len(translated_sentences) != len(said_sentences):
        translated_sentences, said_sentences = [list(translated)], [list(said)]
    return [
        # The spoken word the share (place + 1) / T of the S spoken words reaches, rounding up.
        spoken[-(-(place + 1) * len(spoken) // len(words)) - 1][1]
        for words, spoken in zip(translated_sentences, said_sentences, strict=True)
        for place in range(len(words))
    ]


def _sentences[T](words: Sequence[T], text: Callable[[T], str]) -> list[list[T]]:
    sentences: list[list[T]] = [[]]
    for word in words:
        if not sentences[-1] or not text(sentences[-1][-1]).endswith(SENTENCE_ENDS):
            sentences[-1].append(word)
        else:
            sentences.append([word])
    return sentences


def _spoken_in_bubbles(played: PlayedTable) -> dict[int, list[tuple[str, float]]]:
    bubble_of: dict[int, int] = {}
    for record in played.shown.values():
        for showing in record:
            shown_lines = [
                (line.id if isinstance(line, LiveLine) else played.saved[line.id].live_line, _words_of(line))
                for line in showing.lines
            ]
            for bubble in showing.bubbles:
                grey = bubble.spoken
                # Of two Live lines ending with as many of its grey words, the later shown.
                alike, line = max(
                    ((_alike_at_the_end(grey, words), line) for line, words in shown_lines), default=(0, 0)
                )
                if alike:
                    bubble_of.setdefault(line, bubble.id)
    spoken: dict[int, list[tuple[str, float]]] = {}
    for saved in sorted(played.saved, key=lambda line: line.words[0].start):
        if saved.live_line in bubble_of:
            spoken.setdefault(bubble_of[saved.live_line], []).extend((word.text, word.end) for word in saved.words)
    return spoken


def _alike_at_the_end(one: Sequence[ShownWord], other: Sequence[ShownWord]) -> int:
    alike = 0
    while alike < min(len(one), len(other)) and _kept(one[-1 - alike], other[-1 - alike]):
        alike += 1
    return alike


def _first_shown_at(records: Iterable[Sequence[Shown]], bubble: int, place: int) -> float:
    return min(
        showing.at
        for record in records
        for showing in record
        for shown in showing.bubbles
        if shown.id == bubble and len(shown.translated) > place
    )


def _settled_at(records: Iterable[Sequence[Shown]], bubble: int, place: int, word: ShownWord) -> float:
    settled = []
    for record in records:
        before: ShownWord | None = None
        changed_at: float | None = None
        for showing in record:
            now = next(
                (
                    words[place] if place < len(words := shown.translated) else None
                    for shown in showing.bubbles
                    if shown.id == bubble
                ),
                None,
            )
            if now != before:
                changed_at, before = showing.at, now
        if before == word and changed_at is not None:
            settled.append(changed_at)
    return min(settled)


def _translated_read(showing: Shown) -> tuple[ShownWord, ...]:
    return tuple(word for bubble in showing.bubbles for word in bubble.translated)


def score(played: PlayedTable, clip: TestClip) -> ClipScore:
    """`clip`, as `played`, scored against its Answer key (ADRs 142 and 143), however many people said it and
    however many Temporary voices it is credited to. What a Phone reading a Spoken language showed is read from its
    Bubbles, its words in Bubble order, and what any other Phone showed from its lines (ADR 165). An Answer key with
    no words left after the clean-up is a bug."""
    answer_key = clip.answer_key
    # Cleaned word by word, unlike CHiME-8's line by line, since both sides here time every word: each keeps its own
    # timing rather than one spread evenly over a line up to 20 s long. Only clean-ups that join words differ.
    said = _segments(
        _Spoken(line.speaker, word.text, word.start_s, word.end_s, turn=number)
        for number, line in enumerate(answer_key)
        for word in line.words
    )
    shown_at, final_at = _first_showings(played)
    # A Saved line's id is its place as saved.
    in_order = sorted(enumerate(played.saved), key=lambda numbered: numbered[1].words[0].start)
    heard = _segments(
        _Spoken(
            f"voice {line.voice}",
            # A Drowned word says a word was said there, not which: no word (spec #709).
            "" if word.kind == "drowned" else word.text,
            word.start,
            word.end,
            (shown_at[number, place], final_at[number, place]),
            guessed=word.kind == "guessed",
        )
        for number, line in in_order
        for place, word in enumerate(line.words)
    )
    assert said, "an Answer key always has words"
    # MeetEval takes a session with no segment for a missing one, so a Transcript with no words is one empty segment.
    nothing_heard = _Segment(
        session_id=SESSION,
        speaker="nobody",
        words="",
        start_time=0.0,
        end_time=0.0,
        said=(0.0, 0.0),
        shown=None,
        turn=None,
        guessed=False,
    )
    scored_heard = heard or [nothing_heard]
    pairs, scored = _tcpwer(said, scored_heard)
    whoever = _greedy_tcorc_wer_errors(said, scored_heard)
    # MeetEval passes each word's other values through, as it promises, so each keeps when it was said and shown.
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

    def the_same_word_then(one: _Segment, other: _Segment) -> bool:
        return bool(
            one["words"] == other["words"] and one["said"][0] < other["said"][1] and other["said"][0] < one["said"][1]
        )

    def an_overheard_copy(extra: _Segment) -> bool:
        """An Overheard copy (ADR 142): said then, and kept more than once then by the Transcript."""
        return any(the_same_word_then(extra, said) for said in said_words) and (
            sum(the_same_word_then(extra, other) for other in heard) > 1
        )

    overheard = [extra for nobody, extra in aligned if nobody is None and an_overheard_copy(extra)]

    # Whether each short reply's words are in its speaker's voice, right or misheard.
    short = {number for number, line in enumerate(answer_key) if line.end_s - line.start_s <= SHORT_REPLY_SECONDS}
    in_their_voice: dict[int, list[bool]] = {}
    for person, voice in aligned:
        if person is not None and person["turn"] in short:
            in_their_voice.setdefault(person["turn"], []).append(voice is not None)

    right = [
        (person, word)
        for person, word in aligned
        if person is not None and word is not None and person["words"] == word["words"]
    ]

    changes, last_change = _voice_changes(played.shown.values())
    return ClipScore(
        words_said=scored.length,
        wrong_words=scored.errors,
        wrong_words_whoever_said_them=whoever,
        missed_words=scored.deletions,
        extra_words=scored.insertions,
        misheard_words=scored.substitutions,
        overheard_copy_words=len(overheard),
        firsts=tuple(word["shown"][0] - person["said"][1] for person, word in right),
        finals=tuple(word["shown"][1] - person["said"][1] for person, word in right),
        short_replies=len(in_their_voice),
        short_replies_credited=sum(all(words) for words in in_their_voice.values()),
        erased_words=_erased(played),
        final_words=sum(len(line.words) for line in played.saved),
        voice_changes=changes,
        saved_lines=len(played.saved),
        last_voice_change_s=last_change,
        corrected_lines=len(played.renamed),
        corrected_words=sum(len(renamed.line.words) for renamed in played.renamed),
        correction_waits=tuple(renamed.at - renamed.line.words[-1].end for renamed in played.renamed),
        names=_names(played, clip),
        guessed_words=sum(word["guessed"] for word in heard),
        guessed_right_words=sum(word["guessed"] for _, word in right),
        misheard_as_heard_words=sum(
            person is not None and word is not None and person["words"] != word["words"] and not word["guessed"]
            for person, word in aligned
        ),
    )


def _names(played: PlayedTable, clip: TestClip) -> dict[str, NamedWords]:
    """Every Phone's reader pooled, a line's name at Final being the last any Phone showed it with (ADR 144)."""
    last_named: dict[int, str | None] = {}
    named: dict[int, set[str]] = {}
    for shown in sorted((shown for record in played.shown.values() for shown in record), key=lambda shown: shown.at):
        for showing in shown.lines:
            if isinstance(showing, LineSaved):
                name = shown.names.get(showing.voice)
                last_named[showing.id] = name
                named.setdefault(showing.id, set()).update([name] if name is not None else [])
    words = {line.speaker: [0, 0, 0] for line in clip.answer_key}
    for number, line in enumerate(played.saved):
        for person in clip.who_said(line):
            if person is not None:
                counted = words[person]
                counted[0] += 1
                counted[1] += last_named[number] == person
                counted[2] += any(name != person for name in named[number])
    return {person: NamedWords(*counted) for person, counted in words.items()}


def _first_showings(played: PlayedTable) -> tuple[dict[tuple[int, int], float], dict[tuple[int, int], float]]:
    saved_of = {line.live_line: number for number, line in enumerate(played.saved)}
    shown_at: dict[tuple[int, int], float] = {}
    final_at: dict[tuple[int, int], float] = {}
    showings = sorted(
        (showing for name in played.shown for showing in _read_by(played, name).lines_shown(played, name)),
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
    # shortcut: a reader of Bubbles can't always tell which of two lines alike a Bubble's words are, as when one
    # person, heard as two voices on two Phones, said one word in both before the voices were joined (#712); such a
    # line's words count as final when its Saved line first reached a Phone. Upgrade if a Scenario's Final moves on it.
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


# A line a Phone was sent, by the id of its Live line, as Bubbles hold each line: a Saved line is its Live line's.
type _LineKey = int


# Each line whose words a Phone showed at one moment, with how many of them, from the first, it showed final.
type _LinesShown = tuple[float, list[tuple[LineSaved | LiveLine, int]]]


@dataclass(frozen=True)
class _Reader:
    """How one Phone's reader read what it showed: `lines_shown`, each line whose words it showed, and when; and
    `words_read`, the words it read in one showing, in order."""

    lines_shown: Callable[[PlayedTable, str], Iterator[_LinesShown]]
    words_read: Callable[[Shown], tuple[ShownWord, ...]]


def _read_by(played: PlayedTable, phone: str) -> _Reader:
    """How the reader of the Phone named `phone` read it: in its Bubbles, as heard, for a Phone reading a Spoken
    language, and otherwise in its lines (ADR 165)."""
    return _IN_BUBBLES if phone in played.as_heard else _IN_LINES


def _in_lines(played: PlayedTable, phone: str) -> Iterator[_LinesShown]:
    for showing in played.shown[phone]:
        yield (
            showing.at,
            [(line, len(_words_of(line) if isinstance(line, LineSaved) else line.final)) for line in showing.lines],
        )


def _in_bubbles(played: PlayedTable, phone: str) -> Iterator[_LinesShown]:
    """Each Bubble as heard the Phone named `phone` was sent, as it arrived, by the lines it showed. Such a Bubble
    shows its lines' words one line after another, its final words first, each line as the Phone was sent it at some
    moment up to then: a line's message goes before its Bubble's, though a Bubble sent while its speech changed may
    show a line as it was before. A Bubble that can't be split into lines so is a bug."""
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
        final = len(message.translated)
        words = (*message.translated, *message.spoken)
        lines = _split_into_lines(words, sent, shown_in, ended, message.id)
        assert lines is not None, f"a Bubble as heard shows its lines' words one after another (ADR 165): {message}"
        showed: list[tuple[LineSaved | LiveLine, int]] = []
        for line, count in lines:
            shown_in[_line_key(line)] = message.id
            showed.append((line, max(0, min(final - sum(each for _, each in showed), count))))
        yield received.at, showed


def _split_into_lines(
    words: Sequence[ShownWord],
    sent: Mapping[ShownWord, Mapping[tuple[_LineKey, tuple[ShownWord, ...]], tuple[int, LineSaved | LiveLine]]],
    shown_in: Mapping[_LineKey, int],
    ended: Set[_LineKey],
    bubble: int,
) -> list[tuple[LineSaved | LiveLine, int]] | None:
    """`words`, the Bubble `bubble`'s, as lines `sent`, by their first word, one after another, each line once, with
    how many words each gives, or None when they can't be. Lines alike are told apart by the Bubble each was last
    shown in: its own first, then none, then another's, then a Live line that `ended`; and, of those alike there, the
    one sent last first."""

    def fits_at(at: int, said: tuple[ShownWord, ...]) -> bool:
        return tuple(words[at : at + len(said)]) == said

    # Whether the words from each place on can be lines one after another at all, were each line allowed more than
    # once: a line is tried only where the words after it can.
    can_end = [False] * len(words) + [True]
    for at in reversed(range(len(words))):
        can_end[at] = any(can_end[at + len(said)] for _, said in sent.get(words[at], {}) if fits_at(at, said))
    # Lines that could be shown here with the same words are alike for splitting: where the rest of the words can't
    # be split with some of them used, they can't with any others of them used either. So each place is tried once
    # for each count of each kind used. Without both, a Bubble whose words many lines start alike, as runs of "…" do,
    # is split by trying every order of those lines (#717).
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


def _erased(played: PlayedTable) -> int:
    """The most any one Phone's reader lost, as every Phone is sent each line at once (ADR 143)."""
    return max(
        (_lost_by_a_reader(record, _read_by(played, name).words_read) for name, record in played.shown.items()),
        default=0,
    )


def _voice_changes(shown: Iterable[Sequence[Shown]]) -> tuple[int, float | None]:
    """The most changes, and the longest wait, any one Phone showed (ADR 143)."""
    most = 0
    longest: float | None = None
    for record in shown:
        first_at: dict[int, float] = {}
        voice_of: dict[int, int] = {}
        changes = 0
        for showing in record:
            for line in showing.lines:
                if not isinstance(line, LineSaved):
                    continue
                first_at.setdefault(line.id, showing.at)
                if voice_of.setdefault(line.id, line.voice) != line.voice:
                    voice_of[line.id] = line.voice
                    changes += 1
                    waited = showing.at - first_at[line.id]
                    longest = waited if longest is None else max(longest, waited)
        most = max(most, changes)
    return most, longest


def _lost_by_a_reader(record: Sequence[Shown], read: Callable[[Shown], tuple[ShownWord, ...]]) -> int:
    lost = 0
    for before, now in itertools.pairwise(read(showing) for showing in record):
        lost += len(before) - _most_kept_in_order(before, now)
    return lost


def _words_read(showing: Shown) -> tuple[ShownWord, ...]:
    return tuple(word for line in showing.lines for word in _words_of(line))


def _bubble_words_read(showing: Shown) -> tuple[ShownWord, ...]:
    return tuple(word for bubble in showing.bubbles for word in (*bubble.translated, *bubble.spoken))


_IN_LINES = _Reader(_in_lines, _words_read)
_IN_BUBBLES = _Reader(_in_bubbles, _bubble_words_read)


def _words_of(line: LineSaved | LiveLine) -> tuple[ShownWord, ...]:
    return (*line.final, *line.provisional) if isinstance(line, LiveLine) else line.words


def _kept(before: ShownWord, now: ShownWord) -> bool:
    """Whether the word shown `before` is still shown as `now`: as itself, or as a "…" giving way to its Guessed word,
    which takes nothing back (spec #709); a Guessed word taken back is."""
    return before == now or (before.kind == "drowned" and now.kind == "guessed")


def _most_kept_in_order(one: Sequence[ShownWord], other: Sequence[ShownWord]) -> int:
    """Their longest common subsequence's length, a word kept as `_kept` says; ends alike are counted at once, as most
    of what a Phone shows is Saved lines that never change."""
    alike_at_the_start = 0
    while alike_at_the_start < min(len(one), len(other)) and _kept(one[alike_at_the_start], other[alike_at_the_start]):
        alike_at_the_start += 1
    one, other = one[alike_at_the_start:], other[alike_at_the_start:]
    alike_at_the_end = _alike_at_the_end(one, other)
    one, other = one[: len(one) - alike_at_the_end], other[: len(other) - alike_at_the_end]
    row = [0] * (len(other) + 1)
    for this in one:
        diagonal = 0
        for column, that in enumerate(other, start=1):
            diagonal, row[column] = (
                row[column],
                diagonal + 1 if _kept(this, that) else max(row[column], row[column - 1]),
            )
    return alike_at_the_start + alike_at_the_end + row[-1]


# MeetEval's meeteval.wer.tcpwer and meeteval.wer.greedy_tcorcwer for one session, from its own public parts and
# settings, without its refusal past 20 and 10 speakers, which a split Transcript or the Big table passes (ADR 142).


def _tcpwer(said: list["_Segment"], heard: list["_Segment"]) -> tuple[list[tuple[Any, Any]], ErrorRate]:
    """The person paired with each voice, either None when unpaired, and the errors summed over the pairs."""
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


def _greedy_tcorc_wer_errors(said: list["_Segment"], heard: list["_Segment"]) -> int:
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
    speaker: str
    text: str
    start: float
    end: float
    shown: tuple[float, float] | None = None
    turn: int | None = None
    guessed: bool = False


class _Segment(TypedDict):
    """One word as MeetEval takes it, in its own keys, and as it hands it back: `said` and `shown` keep when it was said
    and first and finally shown, `turn` its Answer key turn, when it has one, and `guessed` whether it is a Guessed
    word."""

    session_id: str
    speaker: str
    words: str
    start_time: float
    end_time: float
    said: tuple[float, float]
    shown: tuple[float, float] | None
    turn: int | None
    guessed: bool


def _segments(words: Iterable[_Spoken]) -> list[_Segment]:
    return [
        _Segment(
            session_id=SESSION,
            speaker=word.speaker,
            words=cleaned,
            start_time=word.start,
            end_time=word.end,
            said=(word.start, word.end),
            shown=word.shown,
            turn=word.turn,
            guessed=word.guessed,
        )
        for word in words
        if (cleaned := _clean_up(word.text))
    ]
