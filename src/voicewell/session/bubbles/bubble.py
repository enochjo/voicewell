"""One Bubble in one Target language: the speech in it, the clauses of its translation shown, and which of its words
wait to be translated."""

import dataclasses
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from voicewell.session.bubbles.ready_clauses import ends_a_sentence
from voicewell.session.bubbles.translator import Clause

# The marks shown once where two joined Bubbles' clauses meet, if both give them.
_MARKS = ".,?!。，？！、។"

# Where a word is: its Live line, and its place there.
type _At = tuple[int, int]


@dataclass(frozen=True, kw_only=True)
class Speech:
    """One stretch of one voice's speech as heard now, on Live line `line`. `voice` is its Voice's number:
    None while unknown, an early guess until `saved`. Its first `final` words are final, the rest may still change; it
    has none once all were taken back. Once `saved`, every word is final and none changes. `said_at` and
    `ends_at` are in seconds on the session's clock, as is each final word's start and end in `final_spans`."""

    line: int
    voice: int | None
    said_at: float
    words: tuple[str, ...]
    final: int
    saved: bool
    ends_at: float
    final_spans: tuple[tuple[float, float], ...]

    @classmethod
    def ended(cls, line: int) -> "Speech":
        """The Live line `line` ended with no word final, so none of its words shows any more."""
        return cls(line=line, voice=None, said_at=0.0, words=(), final=0, saved=False, ends_at=0.0, final_spans=())


@dataclass(frozen=True)
class ClauseNow:
    """One clause a translated Bubble shows: its translation, `text`, as `BubbleNow.translated` shows it, and where each
    word it translates is, `at`, by Live line and place there, in the order said."""

    text: str
    at: tuple[_At, ...]


@dataclass(frozen=True)
class BubbleNow:
    """One Bubble as it shows now in one Target language; only the same speech in another has its `id`. `voice` is None
    until its first Saved line. As heard, `translated` holds the Final words and `partial` the Partial words, in grey. Translated,
    it holds its shown `clauses`, `heard` the words behind them, beneath, and it is `speaking` while more may show; it
    is `not_translated` when no Phone speaks its language."""

    id: int
    voice: int | None
    translated: tuple[str, ...]
    partial: tuple[str, ...]
    heard: tuple[str, ...]
    speaking: bool
    not_translated: bool = False
    clauses: tuple[ClauseNow, ...] = field(default=(), compare=False)


@dataclass(frozen=True)
class BubbleGone:
    """The Bubble `id` shows no more, as every word it showed was taken back."""

    id: int


@dataclass(frozen=True)
class Untranslated:
    """A run of a Bubble's final words in none of its shown clauses: where each is, `at`; the words, `said`; and whether
    it is `finished`, so no more words can join it. It was said from `starts_at` to `ends_at`, in seconds on the
    session's clock."""

    at: tuple[_At, ...]
    said: tuple[str, ...]
    finished: bool
    starts_at: float = field(compare=False)
    ends_at: float = field(compare=False)


class Bubble:
    """One Bubble in one Target language, begun at `said_at` seconds on the session's clock, empty until it hears.
    `speaker` is the Voice last heard in it, an early guess included; `voice` the one it shows, None until its first
    Saved line. It takes new Live lines while `open`."""

    def __init__(self, id: int, said_at: float) -> None:
        self.id = id
        self.said_at = said_at
        self.speaker: int | None = None
        self.voice: int | None = None
        self.open = True
        # Its speech by Live line, and its clauses shown, each in the order said. A shown clause never changes.
        self._lines: dict[int, Speech] = {}
        self._shown: list[ClauseNow] = []
        # The words last asked about, so none unchanged is asked about again, and whether their answer is still out.
        self._asked: Untranslated | None = None
        self._asking = False

    @property
    def lines(self) -> Mapping[int, Speech]:
        """Its speech by Live line, in the order said; none once every word was taken back."""
        return self._lines

    @property
    def words(self) -> tuple[str, ...]:
        return tuple(word for speech in self._lines.values() for word in speech.words)

    @property
    def ends_at(self) -> float:
        return max(speech.ends_at for speech in self._lines.values())

    def hear(self, speech: Speech) -> None:
        """`speech`, new in it or changed, is as it is now, its line gone if no word is left."""
        if not speech.words:
            del self._lines[speech.line]
        elif speech.line in self._lines:
            self._lines[speech.line] = speech
        else:
            # A line held back may join after a later one.
            self._lines = _in_order_said({**self._lines, speech.line: speech})
        if speech.voice is not None:
            self.speaker = speech.voice
        if speech.saved and self.voice is None:
            self.voice = speech.voice

    def end_as_final(self) -> None:
        """It ends as it is, for good, its Partial words gone, and with them each line with no other."""
        self.open = False
        self._lines = {
            line: dataclasses.replace(speech, words=speech.words[: speech.final], saved=True)
            for line, speech in self._lines.items()
            if speech.final
        }

    def give(self, was: int, voice: int, lines: frozenset[int] | None) -> bool:
        """Its speech of Voice `was` on `lines`, or on every line if None, is `voice`'s from now on. Answers whether the
        whole Bubble is too, as one of `was`'s mostly of that speech."""
        given = {
            line for line, speech in self._lines.items() if speech.voice == was and (lines is None or line in lines)
        }
        self._lines = {
            line: dataclasses.replace(speech, voice=voice) if line in given else speech
            for line, speech in self._lines.items()
        }
        whole = self.speaker == was and (lines is None or 2 * len(given) >= len(self._lines))
        if whole:
            self.speaker = voice
            self.voice = voice if self.voice == was else self.voice
        return whole

    def join(self, other: "Bubble") -> None:
        """`other`'s speech is in it from now on, every clause either showed kept, and what is left is asked about
        afresh."""
        self._lines = _in_order_said({**self._lines, **other._lines})
        self._shown = self._marked_once(self._shown, other._shown)
        self.open = self.open or other.open
        self.voice = next((speech.voice for speech in self._lines.values() if speech.saved), None)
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
        return BubbleNow(self.id, self.voice, words[:final], words[final:], (), False, not_translated)

    def translated(self) -> BubbleNow:
        """It as it shows in any language but its own."""
        shown = [at for clause in self._shown for at in clause.at]
        return BubbleNow(
            self.id,
            self.voice,
            translated=tuple(word for clause in self._shown for word in clause.text.split()),
            partial=(),
            heard=self._words_at(shown),
            speaking=len(shown) < len(self.words) and (not self._complete or self._asking),
            clauses=tuple(self._shown),
        )

    @property
    def _complete(self) -> bool:
        """Whether no more words can come, and none of its own change."""
        return not self.open and all(speech.saved for speech in self._lines.values())

    def _final_words(self) -> list[_At]:
        """Where each of its final words before its first Partial one is, in the order said."""
        final: list[_At] = []
        for line, speech in self._lines.items():
            final += [(line, place) for place in range(speech.final)]
            if speech.final < len(speech.words):
                break
        return final

    def _untranslated(self) -> Untranslated | None:
        # Never past a shown clause, so no clause spans one moved in by a merge.
        shown = {at for clause in self._shown for at in clause.at}
        run: list[_At] = []
        finished = self._complete
        for at in self._final_words():
            if at not in shown:
                run.append(at)
            elif run:
                finished = True
                break
        if not run:
            return None
        spans = [self._lines[line].final_spans[place] for line, place in (run[0], run[-1])]
        return Untranslated(tuple(run), self._words_at(run), finished, starts_at=spans[0][0], ends_at=spans[1][1])

    def _words_at(self, at: Iterable[_At]) -> tuple[str, ...]:
        return tuple(self._lines[line].words[place] for line, place in at)

    def _in_order(self, clauses: Iterable[ClauseNow]) -> list[ClauseNow]:
        """`clauses`, each of its words, in the order said."""
        order = {line: number for number, line in enumerate(self._lines)}
        return sorted(clauses, key=lambda clause: (order[clause.at[0][0]], clause.at[0][1]))

    def _marked_once(self, mine: list[ClauseNow], others: list[ClauseNow]) -> list[ClauseNow]:
        """The clauses `mine` and `others`, of two Bubbles made this one, in the order said, a mark both give where one's
        meets the other's shown once. A lone mark stays."""
        ours = {clause.at for clause in mine}
        joined: list[ClauseNow] = []
        for clause in self._in_order([*mine, *others]):
            first, _, rest = clause.text.partition(" ")
            if (
                joined
                and (joined[-1].at in ours) != (clause.at in ours)
                and first
                and not first.strip(_MARKS)
                and joined[-1].text.endswith(first)
            ):
                clause = dataclasses.replace(clause, text=rest)
            joined.append(clause)
        return joined


def _in_order_said(lines: Mapping[int, Speech]) -> dict[int, Speech]:
    return dict(sorted(lines.items(), key=lambda heard: (heard[1].said_at, heard[0])))
