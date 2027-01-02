from collections.abc import Callable, Iterable, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from functools import partial
from typing import Literal, Protocol

from voicewell.session.asks import Asks, AsksWriter, ItsSession
from voicewell.session.ids import TurnId
from voicewell.session.messages import Bubble, BubbleGone, Progress, Words, joined, plain, sure
from voicewell.session.turns import Settled, TurnNow, Turns
from voicewell.session.writer import ToTranslate
from voicewell.shared.languages import LanguageCode

__all__ = ["Captions", "Reader"]

_READ_ON_FOR_SECONDS = 60.0


class Reader(Protocol):
    def tell(self, message: Bubble | BubbleGone) -> None: ...


@dataclass(frozen=True)
class _Written:
    of: Settled
    words: Words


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


@dataclass(frozen=True, eq=False)
class _StillOut:
    question: _Question
    withdraw: Callable[[], object]


@dataclass(frozen=True)
class _Caption:
    last: _Written | None
    asked: _Asking | None
    still_out: tuple[_StillOut, ...]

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

    def asks(self, question: _Question, withdraw: Callable[[], object]) -> "_Caption":
        still_worth_reading = [each for each in self.still_out if question.about.goes_on_from(each.question.about)]
        return replace(
            self,
            asked=_Asking(question, "asked"),
            still_out=(*still_worth_reading[:1], _StillOut(question, withdraw)),
        )

    def is_answered(self, question: _Question) -> "_Caption":
        return replace(self, still_out=tuple(each for each in self.still_out if each.question is not question))

    def came(self, about: Settled, words: Words, *, now: Settled | None) -> "_Caption":
        if self._asked_of(about) is not None:
            return _Caption(_Written(about, words), None, ())
        still_stands = now is not None and now.goes_on_from(about)
        return replace(self, last=_Written(about, words)) if still_stands else self

    def came_to_nothing(self, question: _Question, now: Settled | None) -> "_Caption":
        if self.asked is None or self.asked.question is not question:
            return self
        asked = _Asking(question, "came_to_nothing")
        if now is None or not asked.is_given_up_on(now):
            return replace(self, asked=asked)
        still_reads = self.last is not None and now.keeps_some_of(self.last.of)
        return replace(self, last=self.last if still_reads else None, asked=asked)

    def for_new_readers(self) -> "_Caption":
        if self.asked is None or self.asked.stands == "asked":
            return self
        return replace(self, asked=replace(self.asked, stands="wanted_anew"))


_NOTHING_YET = _Caption(None, None, ())


@dataclass(frozen=True)
class _BubbleRead:
    language: LanguageCode
    is_awaited: bool
    shown: Bubble | None


class _BubblesRead:
    def __init__(self, reader: Reader, language: LanguageCode, turns: Iterable[TurnId]) -> None:
        self.language = language
        self._reader = reader
        self._bubbles = {turn: _BubbleRead(language, is_awaited=False, shown=None) for turn in turns}

    def move_to(self, language: LanguageCode, *, still_to_come: AbstractSet[TurnId]) -> Sequence[TurnId]:
        for turn, bubble in self._bubbles.items():
            unfinished = bubble.shown is not None and bubble.shown.progress != "written"
            not_yet_come = bubble.is_awaited and bubble.language != self.language
            self._bubbles[turn] = replace(bubble, is_awaited=unfinished or not_yet_come or turn in still_to_come)
        self.language = language
        return [turn for turn, bubble in self._bubbles.items() if bubble.is_awaited]

    def waits_for(self, turn: TurnId, language: LanguageCode) -> bool:
        bubble = self._bubbles.get(turn)
        return bubble is not None and language == self.language and (bubble.is_awaited or bubble.language == language)

    def follow(self, turn: TurnId) -> None:
        bubble = self._bubbles.get(turn, _BubbleRead(self.language, is_awaited=True, shown=None))
        self._bubbles[turn] = replace(bubble, is_awaited=True)

    def show(self, turn: TurnId, in_language: Callable[[LanguageCode], Bubble]) -> None:
        was = self._bubbles.get(turn)
        if was is None:
            return
        language, shown = was.language, in_language(was.language)
        if was.is_awaited:
            awaited = in_language(self.language)
            if _gives_way(shown, to=awaited):
                language, shown = self.language, awaited
        self._bubbles[turn] = replace(was, language=language, shown=shown)
        if shown != was.shown:
            self._reader.tell(shown)

    def drop(self, turn: TurnId) -> None:
        if self._bubbles.pop(turn, None) is not None:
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
                _withdraw(captions.pop(turn, _NOTHING_YET).still_out)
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
            if (now := self._settled(turn)) is not None and caption.is_coming(now)
        }
        return coming.union(self._turns.still_changing())

    def _settled(self, turn: TurnId) -> Settled | None:
        now = self._turns.now(turn)
        return None if now is None else now.settled

    def _shown_of(self, turn: TurnId) -> TurnNow:
        now = self._turns.now(turn)
        assert now is not None, "a Bubble goes with its turn"
        return now

    def _bring_up_to_date(self, turns: Sequence[TurnId], languages: Iterable[LanguageCode]) -> None:
        for language in languages:
            for turn in turns:
                self._caption(language, turn)
        for turn in turns:
            for bubbles in self._readers.values():
                bubbles.show(turn, partial(self._bubble, turn))

    def _caption(self, language: LanguageCode, turn: TurnId) -> None:
        captions, now = self._in[language], self._settled(turn)
        caption = captions.get(turn)
        if caption is None or now is None:
            return
        writer = self._asks.writer
        if writer is None or now.language == language:
            self._becomes(language, turn, _Caption(_Written(now, now.words), None, ()))
        elif caption.last is not None and caption.is_of(now):
            self._becomes(language, turn, _Caption(_Written(now, caption.last.words), None, ()))
        elif caption.is_to_be_asked(now) and self._is_waited_for(turn, language) and not self._session.is_over:
            question = _Question(language, turn, now)
            self._becomes(language, turn, caption.asks(question, self._ask(writer, question)))

    def _becomes(self, language: LanguageCode, turn: TurnId, caption: _Caption) -> None:
        was, self._in[language][turn] = self._in[language][turn], caption
        _withdraw([each for each in was.still_out if each not in caption.still_out])

    def _ask(self, writer: AsksWriter, question: _Question) -> Callable[[], object]:
        language, turn, about = question.into, question.turn, question.about

        def answered(words: Words | None) -> None:
            if turn in self._in[language]:
                self._in[language][turn] = self._in[language][turn].is_answered(question)
            if words is None:
                nothing_came()
            else:
                now = self._settled(turn)
                self._now(language, turn, lambda caption: caption.came(about, words, now=now))

        def nothing_came() -> None:
            now = self._settled(turn)
            self._now(language, turn, lambda caption: caption.came_to_nothing(question, now))

        request = ToTranslate(language, about.said.voice, about.words, about.or_perhaps, about.before)
        return writer.translated(request, answered, if_late=nothing_came)

    def _now(self, language: LanguageCode, turn: TurnId, become: Callable[[_Caption], _Caption]) -> None:
        captions = self._in[language]
        if turn in captions:
            self._becomes(language, turn, become(captions[turn]))
            self._bring_up_to_date([turn], [language])

    def _progress(self, language: LanguageCode, turn: TurnId) -> Progress:
        now = self._shown_of(turn)
        settled = None if now.being_said else now.settled
        progress = "on_its_way" if settled is None else self._in[language][turn].progress(settled)
        if self._session.is_over:
            return "written" if progress == "written" else "not_captioned"
        return "on_its_way" if now.may_change else progress

    def _bubble(self, turn: TurnId, language: LanguageCode) -> Bubble:
        now, last, progress = self._shown_of(turn), self._in[language][turn].last, self._progress(language, turn)
        settled = now.settled
        finished = progress != "on_its_way"
        heard = joined(() if settled is None else settled.words, sure(now.being_said))
        heard = heard if finished else sure(plain(heard))
        since = None if last is None or settled is None else settled.said_since(last.of)
        if last is None or settled is None or since is None:
            return Bubble(turn, (), heard, progress)
        caption = joined(last.words, since, sure(now.being_said))
        caption = caption if finished else sure(plain(caption))
        as_spoken = self._asks.writer is None or last.of.language == language
        return Bubble(turn, caption, None if as_spoken else heard, progress)


def _withdraw(questions: Iterable[_StillOut]) -> None:
    for each in questions:
        each.withdraw()


def _gives_way(bubble: Bubble, *, to: Bubble) -> bool:
    if "written" in {to.progress, bubble.progress}:
        return to.progress == "written"
    return bool(to.caption) or not bubble.caption or to.progress != bubble.progress
