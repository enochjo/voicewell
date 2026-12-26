import dataclasses
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import NamedTuple, Self

import regex

from voicewell.session.bubbles.ready_clauses import ends_a_sentence
from voicewell.session.bubbles.translator import Clause
from voicewell.session.transcript import Line, SpeechMoved

_MARKS = regex.compile(r"\p{Terminal_Punctuation}+")


class WordAt(NamedTuple):
    line: int
    place: int


@dataclass(frozen=True)
class ClauseNow:
    text: str
    words_at: tuple[WordAt, ...]


@dataclass(frozen=True)
class BubbleNow:
    id: int
    voice: int | None
    final: tuple[str, ...]
    partial: tuple[str, ...]
    heard: tuple[str, ...]
    speaking: bool
    not_translated: bool
    clauses: tuple[ClauseNow, ...]
    words_at: tuple[WordAt, ...]


@dataclass(frozen=True)
class BubblesChanged:
    language: str
    bubbles: tuple[BubbleNow, ...]
    gone: tuple[int, ...]


@dataclass(frozen=True)
class BubbleGone:
    id: int
    into: int


@dataclass(frozen=True)
class BubblesCorrected:
    language: str
    bubbles: tuple[BubbleNow, ...]
    gone: tuple[BubbleGone, ...]


@dataclass(frozen=True)
class Untranslated:
    at: tuple[WordAt, ...]
    said: tuple[str, ...]
    finished: bool
    starts_at: float = field(compare=False)
    ends_at: float = field(compare=False)


class Bubble:
    def __init__(self, bubble_id: int, said_at: float, goes_on_from: tuple[str, ...]) -> None:
        self.id = bubble_id
        self.said_at = said_at
        self.goes_on_from = goes_on_from
        self.latest_voice: int | None = None
        self.voice: int | None = None
        self.open = True
        self._lines: dict[int, Line] = {}
        self._shown: list[ClauseNow] = []
        self._asked: Untranslated | None = None
        self._asking = False

    @property
    def lines(self) -> Mapping[int, Line]:
        return self._lines

    @property
    def words(self) -> tuple[str, ...]:
        return tuple(word for line in self._lines.values() for word in line.texts)

    @property
    def ends_at(self) -> float:
        return max(line.ends_at for line in self._lines.values())

    def hear(self, line: Line) -> None:
        if not line.texts:
            del self._lines[line.id]
        elif line.id in self._lines:
            self._lines[line.id] = line
        else:
            self._lines = _in_order_said({**self._lines, line.id: line})
        if line.voice is not None:
            self.latest_voice = line.voice
        if line.saved and self.voice is None:
            self.voice = line.voice

    def end_as_final(self) -> None:
        self.open = False
        self._lines = {
            line.id: dataclasses.replace(line, partial=(), saved=True) for line in self._lines.values() if line.words
        }

    def give(self, moved: SpeechMoved) -> bool:
        given = {
            line.id
            for line in self._lines.values()
            if line.voice == moved.was and (moved.merged or line.id in moved.lines)
        }
        self._lines = {
            line.id: dataclasses.replace(line, voice=moved.voice) if line.id in given else line
            for line in self._lines.values()
        }
        whole = self.latest_voice == moved.was and (moved.merged or 2 * len(given) >= len(self._lines))
        if whole:
            self.latest_voice = moved.voice
            self.voice = moved.voice if self.voice == moved.was else self.voice
        return whole

    def join(self, other: Self) -> None:
        self._lines = _in_order_said({**self._lines, **other._lines})
        self._shown = self._marked_once(self._shown, others=other._shown)
        self.open = self.open or other.open
        self.voice = next((line.voice for line in self._lines.values() if line.saved), None)
        self._asked = None

    def ask(self, after_seconds: float) -> Untranslated | None:
        waiting = self._untranslated()
        if waiting is None or self._asking or waiting == self._asked:
            return None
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

    def as_heard(self, words: tuple[str, ...], *, not_translated: bool) -> BubbleNow:
        final, words_at = len(self._final_words()), self._all_words_at()
        return BubbleNow(
            self.id,
            self.voice,
            final=words[:final],
            partial=words[final:],
            heard=(),
            speaking=False,
            not_translated=not_translated,
            clauses=(),
            words_at=words_at,
        )

    def translated(self, words: tuple[str, ...]) -> BubbleNow:
        shown = tuple(at for clause in self._shown for at in clause.words_at)
        word_at = dict(zip(self._all_words_at(), words, strict=True))
        return BubbleNow(
            self.id,
            self.voice,
            final=tuple(word for clause in self._shown for word in clause.text.split()),
            partial=(),
            heard=tuple(word_at[at] for at in shown),
            speaking=len(shown) < len(words) and (not self._complete or self._asking),
            not_translated=False,
            clauses=tuple(self._shown),
            words_at=shown,
        )

    @property
    def _complete(self) -> bool:
        return not self.open and all(line.saved for line in self._lines.values())

    def _all_words_at(self) -> tuple[WordAt, ...]:
        return tuple(WordAt(line.id, place) for line in self._lines.values() for place in range(len(line.texts)))

    def _final_words(self) -> list[WordAt]:
        final: list[WordAt] = []
        for line in self._lines.values():
            final += [WordAt(line.id, place) for place in range(len(line.words))]
            if line.partial:
                break
        return final

    def _untranslated(self) -> Untranslated | None:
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
        said = tuple(self._lines[line].words[place].text for line, place in run)
        return Untranslated(tuple(run), said, finished, starts_at=first.start, ends_at=last.end)

    def _in_order(self, clauses: Iterable[ClauseNow]) -> list[ClauseNow]:
        order = {line: number for number, line in enumerate(self._lines)}
        return sorted(clauses, key=lambda clause: (order[clause.words_at[0].line], clause.words_at[0].place))

    def _marked_once(self, mine: Sequence[ClauseNow], *, others: Sequence[ClauseNow]) -> list[ClauseNow]:
        ours = {clause.words_at for clause in mine}
        joined: list[ClauseNow] = []
        for clause in self._in_order([*mine, *others]):
            first, _, rest = clause.text.partition(" ")
            marked_already = (
                joined
                and (joined[-1].words_at in ours) != (clause.words_at in ours)
                and _MARKS.fullmatch(first)
                and joined[-1].text.endswith(first)
            )
            joined.append(dataclasses.replace(clause, text=rest) if marked_already else clause)
        return joined


def _in_order_said(lines: Mapping[int, Line]) -> dict[int, Line]:
    return {line.id: line for line in sorted(lines.values(), key=lambda line: (line.said_at, line.id))}
