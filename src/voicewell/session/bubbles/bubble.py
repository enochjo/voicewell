"""One Bubble in one Target language: the lines in it, the clauses of its translation shown, and which of its words
wait to be translated."""

import dataclasses
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import NamedTuple, Self

from voicewell.session.bubbles.ready_clauses import ends_a_sentence
from voicewell.session.bubbles.translator import Clause
from voicewell.session.transcript import Line, SpeechMoved

# The marks shown once where two joined Bubbles' clauses meet, if both give them.
_MARKS = ".,?!。，？！、។"


class WordAt(NamedTuple):
    """Where a word was said: its line, by id, and its place there, counting from 0, any provisional ones last."""

    line: int
    place: int


@dataclass(frozen=True)
class ClauseNow:
    """One clause a translated Bubble shows: its translation, `text`, and where each word it translates is, in the order
    said."""

    text: str
    words_at: tuple[WordAt, ...]


@dataclass(frozen=True)
class BubbleNow:
    """One Bubble as it shows from now on in one Target language; only the same speech in another has its `id`. Its `voice` is
    None until its first Saved line. In its own language it shows its words, those `final` before any that may still change,
    `partial`; or, `not_translated`, in every language, as no Phone speaks its own."""

    id: int
    voice: int | None
    final: tuple[str, ...]
    partial: tuple[str, ...]
    # Translated, it shows its `clauses`, their words being `final`, over `heard`, the words they translate; and it is
    # `speaking` while more may show.
    heard: tuple[str, ...]
    speaking: bool
    not_translated: bool
    clauses: tuple[ClauseNow, ...]
    # Where each word it shows as heard is: of `final` then `partial`, or, translated, of `heard`.
    words_at: tuple[WordAt, ...]


@dataclass(frozen=True)
class BubbleGone:
    """The Bubble `id` shows no more: every word it showed was taken back, or, unless `into` is None, is part of the Bubble
    `into` from now on."""

    id: int
    into: int | None


@dataclass(frozen=True)
class BubblesChanged:
    """What changed at once of the Bubbles in `language`: each of `bubbles` as it shows from now on, and those `gone`. In a
    `correction`, words shown were found to be another Voice's; any other change is of one Bubble."""

    language: str
    bubbles: tuple[BubbleNow, ...]
    gone: tuple[BubbleGone, ...]
    correction: bool


@dataclass(frozen=True)
class Untranslated:
    """A run of a Bubble's final words in none of its shown clauses: where each is, `at`; the words, `said`; and whether
    it is `finished`, so no more words can join it. It was said from `starts_at` to `ends_at`, in seconds on the
    session's clock."""

    at: tuple[WordAt, ...]
    said: tuple[str, ...]
    finished: bool
    starts_at: float = field(compare=False)
    ends_at: float = field(compare=False)


class Bubble:
    """One Bubble in one Target language, begun at `said_at` seconds on the session's clock, empty until it hears.
    `speaker` is the Voice last heard in it, an early guess included; `voice` the one it shows, None until its first
    Saved line. It takes new lines while `open`."""

    def __init__(self, id: int, said_at: float) -> None:
        self.id = id
        self.said_at = said_at
        self.speaker: int | None = None
        self.voice: int | None = None
        self.open = True
        # Its lines by id, and its clauses shown, each in the order said. A shown clause never changes.
        self._lines: dict[int, Line] = {}
        self._shown: list[ClauseNow] = []
        # The words last asked about, so none unchanged is asked about again, and whether their answer is still out.
        self._asked: Untranslated | None = None
        self._asking = False

    @property
    def lines(self) -> Mapping[int, Line]:
        """Its lines by id, in the order said; none once every word was taken back."""
        return self._lines

    @property
    def words(self) -> tuple[str, ...]:
        return tuple(word for line in self._lines.values() for word in line.texts)

    @property
    def ends_at(self) -> float:
        return max(line.ends_at for line in self._lines.values())

    def hear(self, line: Line) -> None:
        """`line`, new in it or changed, is as it is now, and gone from it if no word is left."""
        if not line.texts:
            del self._lines[line.id]
        elif line.id in self._lines:
            self._lines[line.id] = line
        else:
            # A line held back may join after a later one.
            self._lines = _in_order_said({**self._lines, line.id: line})
        if line.voice is not None:
            self.speaker = line.voice
        if line.saved and self.voice is None:
            self.voice = line.voice

    def end_as_final(self) -> None:
        """It ends as it is, for good, its Partial words gone, and with them each line with no other."""
        self.open = False
        self._lines = {
            id: dataclasses.replace(line, provisional=(), saved=True) for id, line in self._lines.items() if line.words
        }

    def give(self, moved: SpeechMoved) -> bool:
        """Its lines `moved` to another Voice are that one's from now on. Answers whether the whole Bubble is too, as one of
        the Voice they were, mostly of those lines."""
        given = {
            id for id, line in self._lines.items() if line.voice == moved.was and (moved.merged or id in moved.lines)
        }
        self._lines = {
            id: dataclasses.replace(line, voice=moved.voice) if id in given else line
            for id, line in self._lines.items()
        }
        whole = self.speaker == moved.was and (moved.merged or 2 * len(given) >= len(self._lines))
        if whole:
            self.speaker = moved.voice
            self.voice = moved.voice if self.voice == moved.was else self.voice
        return whole

    def join(self, other: Self) -> None:
        """`other`'s lines are in it from now on, every clause either showed kept, and what is left is asked about
        afresh."""
        self._lines = _in_order_said({**self._lines, **other._lines})
        self._shown = self._marked_once(self._shown, other._shown)
        self.open = self.open or other.open
        self.voice = next((line.voice for line in self._lines.values() if line.saved), None)
        self._asked = None

    def ask(self, after_seconds: float) -> Untranslated | None:
        """Its first untranslated words, if they end a sentence, no more can join them or `after_seconds` of them are
        new, then out until `answered`; else None, as while others are out or if already asked about."""
        waiting = self._untranslated()
        if waiting is None or self._asking or waiting == self._asked:
            return None
        # Seconds, not words, so the setting means the same in every language.
        new_from = waiting.starts_at if self._asked is None else self._asked.ends_at
        if (
            not waiting.finished
            and not ends_a_sentence(waiting.said[-1])
            and waiting.ends_at - new_from < after_seconds
        ):
            return None
        self._asked, self._asking = waiting, True
        return waiting

    def answered(self, asked: Untranslated, clauses: Iterable[Clause]) -> bool:
        """`asked` was answered with `clauses`, each shown from now on unless those words changed since; whether any
        is."""
        self._asking = False
        now = self._untranslated()
        words = len(asked.at)
        if now is None or (now.at[:words], now.said[:words]) != (asked.at, asked.said):
            return False
        begins = 0
        shown = []
        for clause in clauses:
            shown.append(ClauseNow(clause.text, asked.at[begins : clause.last_word]))
            begins = clause.last_word
        self._shown = self._in_order([*self._shown, *shown])
        return bool(shown)

    def as_heard(self, *, not_translated: bool) -> BubbleNow:
        """It as it shows in the language it is in, or, `not_translated`, in any when no Phone speaks its own."""
        words, final = self.words, len(self._final_words())
        words_at = tuple(WordAt(id, place) for id, line in self._lines.items() for place in range(len(line.texts)))
        return BubbleNow(
            self.id, self.voice, words[:final], words[final:], (), False, not_translated, clauses=(), words_at=words_at
        )

    def translated(self) -> BubbleNow:
        """It as it shows in any language but its own."""
        shown = tuple(at for clause in self._shown for at in clause.words_at)
        return BubbleNow(
            self.id,
            self.voice,
            final=tuple(word for clause in self._shown for word in clause.text.split()),
            partial=(),
            heard=self._words_at(shown),
            speaking=len(shown) < len(self.words) and (not self._complete or self._asking),
            not_translated=False,
            clauses=tuple(self._shown),
            words_at=shown,
        )

    @property
    def _complete(self) -> bool:
        """Whether no more words can come, and none of its own change."""
        return not self.open and all(line.saved for line in self._lines.values())

    def _final_words(self) -> list[WordAt]:
        """Where each of its final words before its first Partial one is, in the order said."""
        final: list[WordAt] = []
        for id, line in self._lines.items():
            final += [WordAt(id, place) for place in range(len(line.words))]
            if line.provisional:
                break
        return final

    def _untranslated(self) -> Untranslated | None:
        # Never past a shown clause, so no clause spans one moved in by a merge.
        shown = {at for clause in self._shown for at in clause.words_at}
        run: list[WordAt] = []
        finished = self._complete
        for at in self._final_words():
            if at not in shown:
                run.append(at)
            elif run:
                finished = True
                break
        if not run:
            return None
        first, last = (self._lines[line].words[place] for line, place in (run[0], run[-1]))
        return Untranslated(tuple(run), self._words_at(run), finished, starts_at=first.start, ends_at=last.end)

    def _words_at(self, at: Iterable[WordAt]) -> tuple[str, ...]:
        return tuple(self._lines[line].words[place].text for line, place in at)

    def _in_order(self, clauses: Iterable[ClauseNow]) -> list[ClauseNow]:
        """`clauses`, each of its words, in the order said."""
        order = {line: number for number, line in enumerate(self._lines)}
        return sorted(clauses, key=lambda clause: (order[clause.words_at[0].line], clause.words_at[0].place))

    def _marked_once(self, mine: list[ClauseNow], others: list[ClauseNow]) -> list[ClauseNow]:
        """The clauses `mine` and `others`, of two Bubbles made this one, in the order said, a mark both give where one's
        meets the other's shown once. A lone mark stays."""
        ours = {clause.words_at for clause in mine}
        joined: list[ClauseNow] = []
        for clause in self._in_order([*mine, *others]):
            first, _, rest = clause.text.partition(" ")
            if (
                joined
                and (joined[-1].words_at in ours) != (clause.words_at in ours)
                and first
                and not first.strip(_MARKS)
                and joined[-1].text.endswith(first)
            ):
                clause = dataclasses.replace(clause, text=rest)
            joined.append(clause)
        return joined


def _in_order_said(lines: Mapping[int, Line]) -> dict[int, Line]:
    return {line.id: line for line in sorted(lines.values(), key=lambda line: (line.said_at, line.id))}
