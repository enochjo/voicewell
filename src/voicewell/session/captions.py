from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from functools import partial
from typing import Literal, Protocol

from voicewell.session.asks import Asks, ItsSession
from voicewell.session.ids import TurnId
from voicewell.session.messages import Bubble, BubbleGone, Progress
from voicewell.session.spoken_words import said_since
from voicewell.session.turns import Settled, StillSaid, TurnNow, Turns
from voicewell.session.writer import ToTranslate
from voicewell.shared.tasks import Failed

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
    about: Settled


@dataclass(frozen=True)
class _Asking:
    question: _Question
    stands: Literal["on_its_way", "came_to_nothing", "wanted_anew"]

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
        return asked is None or (asked.stands != "on_its_way" and not asked.is_given_up_on(now))

    def is_coming(self, now: Settled) -> bool:
        asked = self._asked_of(now)
        return asked is not None and asked.stands == "on_its_way"

    def came(self, about: Settled, words: str) -> "_Caption":
        return self if self._asked_of(about) is None else _Caption(_Written(about, words), None)

    def came_to_nothing(self, question: _Question, now: TurnNow | None) -> "_Caption":
        if self.asked is None or self.asked.question is not question:
            return self
        asked = _Asking(question, "came_to_nothing")
        return _Caption(None if isinstance(now, Settled) and asked.is_given_up_on(now) else self.last, asked)

    def for_new_readers(self) -> "_Caption":
        if self.asked is None or self.asked.stands == "on_its_way":
            return self
        return replace(self, asked=replace(self.asked, stands="wanted_anew"))


_NOTHING_YET = _Caption(None, None)


@dataclass(frozen=True)
class _ReadBubble:
    language: str
    awaited: bool
    shown: Bubble | None


class _BubblesRead:
    def __init__(self, reader: Reader, language: str, bubbles: Mapping[TurnId, _ReadBubble]) -> None:
        self.language = language
        self._reader = reader
        self._bubbles = dict(bubbles)

    @property
    def awaited(self) -> Sequence[TurnId]:
        return [turn for turn, bubble in self._bubbles.items() if bubble.awaited]

    def moved_to(self, language: str, *, still_to_come: AbstractSet[TurnId]) -> "_BubblesRead":
        def is_awaited(turn: TurnId, bubble: _ReadBubble) -> bool:
            is_unfinished = bubble.shown is not None and bubble.shown.progress != "written"
            has_not_come = bubble.awaited and bubble.language != self.language
            return is_unfinished or has_not_come or turn in still_to_come

        bubbles = {turn: replace(bubble, awaited=is_awaited(turn, bubble)) for turn, bubble in self._bubbles.items()}
        return _BubblesRead(self._reader, language, bubbles)

    def waits_for(self, turn: TurnId, language: str) -> bool:
        bubble = self._bubbles.get(turn)
        return language == self.language and bubble is not None and (bubble.awaited or bubble.language == language)

    def _is_now(self, turn: TurnId, bubble: _ReadBubble) -> None:
        self._bubbles[turn] = bubble

    def follow(self, turn: TurnId) -> None:
        bubble = self._bubbles.get(turn, _ReadBubble(self.language, awaited=True, shown=None))
        self._is_now(turn, replace(bubble, awaited=True))

    def show(self, turn: TurnId, in_language: Callable[[str], Bubble]) -> None:
        before = self._bubbles.get(turn)
        if before is None:
            return
        language, bubble = before.language, in_language(before.language)
        if before.awaited and _gives_way(bubble, to=(awaited := in_language(self.language))):
            language, bubble = self.language, awaited
        self._is_now(turn, _ReadBubble(language, before.awaited, bubble))
        if before.shown != bubble:
            self._reader.tell(bubble)

    def drop(self, turn: TurnId) -> None:
        if self._bubbles.pop(turn, None) is not None:
            self._reader.tell(BubbleGone(turn))


class Captions:
    def __init__(self, asks: Asks, turns: Turns, session: ItsSession) -> None:
        self._asks = asks
        self._turns = turns
        self._session = session
        self._readers: dict[Reader, _BubblesRead] = {}
        self._read_on: dict[str, Callable[[], object]] = {}
        self._in: defaultdict[str, dict[TurnId, _Caption]] = defaultdict(dict)

    def language_of(self, reader: Reader) -> str | None:
        bubbles = self._readers.get(reader)
        return None if bubbles is None else bubbles.language

    def read_by(self, reader: Reader, language: str) -> None:
        bubbles = self._readers.get(reader)
        self.left_by(reader)
        captions = self._in[language]
        if not self._is_read(language):
            for turn, caption in list(captions.items()):
                self._is_now(language, turn, caption.for_new_readers())
        if not self._is_read(language) or bubbles is None:
            self._begin(language, self._on_their_way())
        if (stop_reading_on := self._read_on.pop(language, None)) is not None:
            stop_reading_on()
        if bubbles is None:
            read_here = _ReadBubble(language, awaited=False, shown=None)
            bubbles = _BubblesRead(reader, language, dict.fromkeys(captions, read_here))
        else:
            unfinished_there = {turn for turn in captions if self._progress(language, turn) != "written"}
            bubbles = bubbles.moved_to(language, still_to_come=unfinished_there)
            self._begin(language, bubbles.awaited)
        self._readers[reader] = bubbles
        self._bring_up_to_date(self._turns.in_order(captions), [language])

    def _begin(self, language: str, turns: Iterable[TurnId]) -> None:
        for turn in turns:
            if turn not in self._in[language]:
                self._is_now(language, turn, _NOTHING_YET)

    def _is_now(self, language: str, turn: TurnId, caption: _Caption) -> None:
        self._in[language][turn] = caption

    def left_by(self, reader: Reader) -> None:
        bubbles = self._readers.pop(reader, None)
        if bubbles is not None and not self._is_read(bubbles.language):
            self._read_on[bubbles.language] = self._asks.after(
                _READ_ON_FOR_SECONDS, partial(self._read_no_more, bubbles.language)
            )

    def _read_no_more(self, language: str) -> None:
        del self._read_on[language]

    def changed(self, turn: TurnId) -> None:
        if self._turns.now(turn) is None:
            for captions in self._in.values():
                captions.pop(turn, None)
            for bubbles in self._readers.values():
                bubbles.drop(turn)
            return
        for language in self._in:
            if self._is_read(language):
                self._begin(language, [turn])
        for bubbles in self._readers.values():
            bubbles.follow(turn)
        self._bring_up_to_date([turn], self._in)

    def end(self) -> None:
        every = {turn for captions in self._in.values() for turn in captions}
        self._bring_up_to_date(self._turns.in_order(every), ())

    def _is_read(self, language: str) -> bool:
        return language in self._read_on or any(each.language == language for each in self._readers.values())

    def _is_waited_for(self, turn: TurnId, language: str) -> bool:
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

    def _bring_up_to_date(self, turns: Sequence[TurnId], languages: Iterable[str]) -> None:
        for language in languages:
            for turn in turns:
                self._caption(language, turn)
        for turn in turns:
            for bubbles in self._readers.values():
                bubbles.show(turn, partial(self._bubble, turn))

    def _caption(self, language: str, turn: TurnId) -> None:
        caption, now = self._in[language].get(turn), self._turns.now(turn)
        if caption is None or not isinstance(now, Settled):
            return
        if now.language == language:
            self._is_now(language, turn, _Caption(_Written(now, now.said.words), None))
        elif caption.is_of(now):
            self._is_now(language, turn, replace(caption, asked=None))
        elif caption.is_to_be_asked(now) and self._is_waited_for(turn, language) and not self._session.is_over:
            question = _Question(now)
            self._is_now(language, turn, replace(caption, asked=_Asking(question, "on_its_way")))
            self._ask(language, turn, question)

    def _ask(self, language: str, turn: TurnId, question: _Question) -> None:
        about = question.about

        def answered(words: str | Failed) -> None:
            if isinstance(words, Failed):
                nothing_came()
            else:
                self._becomes(language, turn, lambda caption: caption.came(about, words))

        def nothing_came() -> None:
            now = self._turns.now(turn)
            self._becomes(language, turn, lambda caption: caption.came_to_nothing(question, now))

        request = ToTranslate(language, about.said, about.or_perhaps, about.before)
        self._asks.translated(request, answered, if_late=nothing_came)

    def _becomes(self, language: str, turn: TurnId, become: Callable[[_Caption], _Caption]) -> None:
        caption = self._in[language].get(turn)
        if caption is not None:
            self._is_now(language, turn, become(caption))
            self._bring_up_to_date([turn], [language])

    def _progress(self, language: str, turn: TurnId) -> Progress:
        now = self._turns.now(turn)
        progress = self._in[language][turn].progress(now) if isinstance(now, Settled) else "on_its_way"
        if self._session.is_over:
            return "written" if progress == "written" else "not_captioned"
        return progress if isinstance(now, Settled) and now.certainty != "may_change" else "on_its_way"

    def _bubble(self, turn: TurnId, language: str) -> Bubble:
        now, last, progress = self._turns.now(turn), self._in[language][turn].last, self._progress(language, turn)
        assert now is not None, "a Bubble goes with its turn"
        heard = now.words if isinstance(now, StillSaid) else now.said.words
        since = None if last is None else said_since(last.of.said.words, now=heard)
        if last is None or since is None:
            return Bubble(turn, "", heard, progress)
        in_doubt = progress == "written" and isinstance(now, Settled) and now.certainty == "in_doubt"
        caption = f"{last.words} {since}".strip() + (_NOT_SURE if in_doubt else "")
        return Bubble(turn, caption, None if last.of.language == language else heard, progress)


def _gives_way(bubble: Bubble, *, to: Bubble) -> bool:
    if "written" in {to.progress, bubble.progress}:
        return to.progress == "written"
    return bool(to.caption) or not bubble.caption or to.progress != bubble.progress
