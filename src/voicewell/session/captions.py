from collections.abc import Callable, Iterable, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from functools import partial
from typing import Literal, Protocol

from voicewell.session.asks import Asks, AsksWriter, ItsSession
from voicewell.session.ids import TurnId
from voicewell.session.messages import Bubble, BubbleGone, Progress
from voicewell.session.spoken_words import said_since
from voicewell.session.turns import Settled, StillSaid, Turns
from voicewell.session.writer import ToTranslate
from voicewell.shared.languages import LanguageCode

__all__ = ["Captions", "Reader"]

_NOT_SURE = " (?)"
_READ_ON_FOR_SECONDS = 60.0


class Reader(Protocol):
    def tell(self, message: Bubble | BubbleGone) -> None: ...


@dataclass(frozen=True)
class _Written:
    of: Settled
    words: str


@dataclass(frozen=True)
class _Question:
    into: LanguageCode
    turn: TurnId
    about: Settled


@dataclass(frozen=True)
class _Asking:
    question: _Question
    stands: Literal["asked", "came_to_nothing", "wanted_anew"]

    def is_given_up_on(self, now: Settled) -> bool:
        return self.stands == "came_to_nothing" and self.question.about.end == now.end


@dataclass(frozen=True)
class _Caption:
    last: _Written | None
    asked: _Asking | None

    def _asked_of(self, now: Settled) -> _Asking | None:
        return self.asked if self.asked is not None and self.asked.question.about.same_words_as(now) else None

    def is_of(self, now: Settled) -> bool:
        return self.last is not None and self.last.of.same_words_as(now)

    def progress(self, now: Settled) -> Progress:
        asked = self._asked_of(now)
        if self.is_of(now):
            return "written"
        return "not_captioned" if asked is not None and asked.is_given_up_on(now) else "on_its_way"

    def is_to_be_asked(self, now: Settled) -> bool:
        asked = self._asked_of(now)
        return asked is None or (asked.stands != "asked" and not asked.is_given_up_on(now))

    def is_coming(self, now: Settled) -> bool:
        asked = self._asked_of(now)
        return asked is not None and asked.stands == "asked"

    def came(self, about: Settled, words: str) -> "_Caption":
        return self if self._asked_of(about) is None else _Caption(_Written(about, words), None)

    def came_to_nothing(self, question: _Question, now: Settled | StillSaid | None) -> "_Caption":
        if self.asked is None or self.asked.question is not question:
            return self
        asked = _Asking(question, "came_to_nothing")
        return _Caption(None if isinstance(now, Settled) and asked.is_given_up_on(now) else self.last, asked)

    def for_new_readers(self) -> "_Caption":
        if self.asked is None or self.asked.stands == "asked":
            return self
        return replace(self, asked=replace(self.asked, stands="wanted_anew"))


_NOTHING_YET = _Caption(None, None)


class _BubblesRead:
    def __init__(self, reader: Reader, language: LanguageCode, turns: Iterable[TurnId]) -> None:
        self.language = language
        self._reader = reader
        self._read_in = dict.fromkeys(turns, language)
        self._awaited = set[TurnId]()
        self._shown: dict[TurnId, Bubble] = {}

    def move_to(self, language: LanguageCode, *, still_to_come: AbstractSet[TurnId]) -> AbstractSet[TurnId]:
        unfinished = {turn for turn, bubble in self._shown.items() if bubble.progress != "written"}
        not_yet_come = {turn for turn in self._awaited if self._read_in[turn] != self.language}
        self.language = language
        self._awaited = unfinished | not_yet_come | (still_to_come & self._read_in.keys())
        return self._awaited

    def waits_for(self, turn: TurnId, language: LanguageCode) -> bool:
        return language == self.language and (turn in self._awaited or self._read_in.get(turn) == language)

    def follow(self, turn: TurnId) -> None:
        self._read_in.setdefault(turn, self.language)
        self._awaited.add(turn)

    def show(self, turn: TurnId, in_language: Callable[[LanguageCode], Bubble]) -> None:
        if turn not in self._read_in:
            return
        bubble = in_language(self._read_in[turn])
        if turn in self._awaited:
            awaited = in_language(self.language)
            if _gives_way(bubble, to=awaited):
                self._read_in[turn], bubble = self.language, awaited
        if self._shown.get(turn) != bubble:
            self._shown[turn] = bubble
            self._reader.tell(bubble)

    def drop(self, turn: TurnId) -> None:
        if self._read_in.pop(turn, None) is not None:
            self._awaited.discard(turn)
            self._shown.pop(turn, None)
            self._reader.tell(BubbleGone(turn))


class Captions:
    def __init__(self, asks: Asks, turns: Turns, session: ItsSession) -> None:
        self._asks = asks
        self._turns = turns
        self._session = session
        self._readers: dict[Reader, _BubblesRead] = {}
        self._read_on: dict[LanguageCode, Callable[[], object]] = {}
        self._in: dict[LanguageCode, dict[TurnId, _Caption]] = {}

    def language_of(self, reader: Reader) -> LanguageCode | None:
        bubbles = self._readers.get(reader)
        return None if bubbles is None else bubbles.language

    def read_by(self, reader: Reader, language: LanguageCode) -> None:
        bubbles = self._readers.get(reader)
        self.left_by(reader)
        captions = self._in.setdefault(language, {})
        if not self._is_read(language):
            captions |= {turn: caption.for_new_readers() for turn, caption in captions.items()}
        if not self._is_read(language) or bubbles is None:
            captions |= {turn: _NOTHING_YET for turn in self._on_their_way() if turn not in captions}
        if (stop_reading_on := self._read_on.pop(language, None)) is not None:
            stop_reading_on()
        if bubbles is None:
            bubbles = _BubblesRead(reader, language, captions)
        else:
            unfinished_there = {turn for turn in captions if self._progress(language, turn) != "written"}
            for turn in bubbles.move_to(language, still_to_come=unfinished_there):
                captions.setdefault(turn, _NOTHING_YET)
        self._readers[reader] = bubbles
        self._bring_up_to_date(self._turns.in_order(captions), [language])

    def left_by(self, reader: Reader) -> None:
        bubbles = self._readers.pop(reader, None)
        if bubbles is not None and not self._is_read(bubbles.language):
            self._read_on[bubbles.language] = self._asks.after(
                _READ_ON_FOR_SECONDS, partial(self._read_no_more, bubbles.language)
            )

    def _read_no_more(self, language: LanguageCode) -> None:
        del self._read_on[language]

    def changed(self, turn: TurnId) -> None:
        if self._turns.now(turn) is None:
            for captions in self._in.values():
                captions.pop(turn, None)
            for bubbles in self._readers.values():
                bubbles.drop(turn)
            return
        for language, captions in self._in.items():
            if self._is_read(language):
                captions.setdefault(turn, _NOTHING_YET)
        for bubbles in self._readers.values():
            bubbles.follow(turn)
        self._bring_up_to_date([turn], self._in)

    def end(self) -> None:
        every = {turn for captions in self._in.values() for turn in captions}
        self._bring_up_to_date(self._turns.in_order(every), ())

    def _is_read(self, language: LanguageCode) -> bool:
        return language in self._read_on or any(each.language == language for each in self._readers.values())

    def _is_waited_for(self, turn: TurnId, language: LanguageCode) -> bool:
        return language in self._read_on or any(each.waits_for(turn, language) for each in self._readers.values())

    def _on_their_way(self) -> AbstractSet[TurnId]:
        coming = {
            turn
            for language, captions in self._in.items()
            if self._is_read(language)
            for turn, caption in captions.items()
            if isinstance(now := self._turns.now(turn), Settled) and caption.is_coming(now)
        }
        return coming.union(self._turns.still_changing())

    def _bring_up_to_date(self, turns: Sequence[TurnId], languages: Iterable[LanguageCode]) -> None:
        for language in languages:
            for turn in turns:
                self._caption(language, turn)
        for turn in turns:
            for bubbles in self._readers.values():
                bubbles.show(turn, partial(self._bubble, turn))

    def _caption(self, language: LanguageCode, turn: TurnId) -> None:
        captions, now = self._in[language], self._turns.now(turn)
        caption = captions.get(turn)
        if caption is None or not isinstance(now, Settled):
            return
        writer = self._asks.writer
        if writer is None or now.language == language:
            captions[turn] = _Caption(_Written(now, now.said.words), None)
        elif caption.is_of(now):
            captions[turn] = replace(caption, asked=None)
        elif caption.is_to_be_asked(now) and self._is_waited_for(turn, language) and not self._session.is_over:
            question = _Question(language, turn, now)
            captions[turn] = replace(caption, asked=_Asking(question, "asked"))
            self._ask(writer, question)

    def _ask(self, writer: AsksWriter, question: _Question) -> None:
        language, turn, about = question.into, question.turn, question.about

        def answered(words: str | None) -> None:
            if words is None:
                nothing_came()
            else:
                self._now(language, turn, lambda caption: caption.came(about, words))

        def nothing_came() -> None:
            now = self._turns.now(turn)
            self._now(language, turn, lambda caption: caption.came_to_nothing(question, now))

        request = ToTranslate(language, about.said, about.or_perhaps, about.before)
        writer.translated(request, answered, if_late=nothing_came)

    def _now(self, language: LanguageCode, turn: TurnId, become: Callable[[_Caption], _Caption]) -> None:
        captions = self._in[language]
        if turn in captions:
            captions[turn] = become(captions[turn])
            self._bring_up_to_date([turn], [language])

    def _progress(self, language: LanguageCode, turn: TurnId) -> Progress:
        now = self._turns.now(turn)
        progress = self._in[language][turn].progress(now) if isinstance(now, Settled) else "on_its_way"
        if self._session.is_over:
            return "written" if progress == "written" else "not_captioned"
        return "on_its_way" if isinstance(now, StillSaid) or now is None or now.may_change else progress

    def _bubble(self, turn: TurnId, language: LanguageCode) -> Bubble:
        now, last, progress = self._turns.now(turn), self._in[language][turn].last, self._progress(language, turn)
        assert now is not None, "a Bubble goes with its turn"
        heard = now.words if isinstance(now, StillSaid) else now.said.words
        since = None if last is None else said_since(last.of.said.words, now=heard)
        if last is None or since is None:
            return Bubble(turn, "", heard, progress)
        in_doubt = progress == "written" and isinstance(now, Settled) and not now.sure
        caption = f"{last.words} {since}".strip() + (_NOT_SURE if in_doubt else "")
        as_spoken = self._asks.writer is None or last.of.language == language
        return Bubble(turn, caption, None if as_spoken else heard, progress)


def _gives_way(bubble: Bubble, *, to: Bubble) -> bool:
    if "written" in {to.progress, bubble.progress}:
        return to.progress == "written"
    return bool(to.caption) or not bubble.caption or to.progress != bubble.progress
