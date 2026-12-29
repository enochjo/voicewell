from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from functools import partial
from typing import Protocol

from voicewell.session import bubble_life, caption_life, language_life
from voicewell.session.asks import Asks, ItsSession
from voicewell.session.bubble_life import (
    BubbleHappening,
    BubbleRead,
    Drawn,
    DrawnInBoth,
    LeftWithItsTurn,
    ReadsInstead,
    ReadsInsteadTooSoon,
    TurnChanged,
    is_awaited,
    language_of,
    shown_as,
)
from voicewell.session.caption_life import (
    Came,
    CaptionHappening,
    CaptionNow,
    IsFollowed,
    IsSaidAs,
    IsWaitedFor,
    ItsTurnWent,
    NewReadersCame,
    NothingCame,
    NothingCameThoughSaid,
    Question,
    asks,
    is_coming,
    last_in,
    progress_of,
)
from voicewell.session.ids import TurnId
from voicewell.session.language_life import LanguageHappening, LanguageNow, LastReaderLeft, NobodyCameBack, ReaderCame
from voicewell.session.messages import Bubble, BubbleGone, Progress, is_written
from voicewell.session.spoken_words import said_since
from voicewell.session.turn_life import TurnNow, is_in_doubt, may_still_change, sentence_of, words_of
from voicewell.session.turns import Turns
from voicewell.session.writer import ToTranslate
from voicewell.shared.languages import Language
from voicewell.shared.tasks import Failed

__all__ = ["Captions", "Reader"]

_NOT_SURE = " (?)"
_READ_ON_FOR_SECONDS = 60.0


class Reader(Protocol):
    def tell(self, message: Bubble | BubbleGone) -> None: ...


class _BubblesRead:
    def __init__(self, reader: Reader) -> None:
        self._reader = reader
        self._bubbles: dict[TurnId, BubbleRead] = {}

    @property
    def awaited(self) -> Sequence[TurnId]:
        return [turn for turn, bubble in self._bubbles.items() if is_awaited(bubble)]

    def reads_instead(self, language: Language, *, before: Language, still_to_come: AbstractSet[TurnId]) -> None:
        for turn in list(self._bubbles):
            too_soon = turn in still_to_come
            self._happens(
                turn,
                ReadsInsteadTooSoon(language, before=before) if too_soon else ReadsInstead(language, before=before),
            )

    def follow(self, turns: Iterable[TurnId]) -> None:
        for turn in turns:
            self._happens(turn, TurnChanged())

    def drop(self, turn: TurnId) -> None:
        self._happens(turn, LeftWithItsTurn())

    def show(self, turn: TurnId, in_language: Callable[[Language], Bubble | None], *, theirs: Language) -> None:
        if (before := self._bubbles.get(turn)) is not None:
            language = language_of(before, theirs=theirs)
            as_read, in_theirs = in_language(language), None if language == theirs else in_language(theirs)
            assert as_read is not None, "a Bubble is read in a language that its turn is captioned in"
            self._happens(turn, Drawn(as_read) if in_theirs is None else DrawnInBoth(as_read, in_theirs=in_theirs))

    def _happens(self, turn: TurnId, happened: BubbleHappening) -> None:
        before = self._bubbles.get(turn)
        now = bubble_life.after(before, happened)
        if now is not None:
            self._bubbles[turn] = now
        elif before is not None:
            del self._bubbles[turn]
            self._reader.tell(BubbleGone(turn))
        shown = shown_as(now)
        if shown is not None and shown != shown_as(before):
            self._reader.tell(shown)


@dataclass(frozen=True)
class _Reads:
    language: Language
    bubbles: _BubblesRead

    def waits_for(self, turn: TurnId, language: Language) -> bool:
        return language == self.language and turn in self.bubbles.awaited


class Captions:
    def __init__(self, asks: Asks, turns: Turns, session: ItsSession) -> None:
        self._asks = asks
        self._turns = turns
        self._session = session
        self._readers: dict[Reader, _Reads] = {}
        self._read_on: dict[Language, LanguageNow] = {}
        self._ends_reading_on: dict[Language, Callable[[], object]] = {}
        self._in: defaultdict[Language, dict[TurnId, CaptionNow]] = defaultdict(dict)

    def language_of(self, reader: Reader) -> Language | None:
        reads = self._readers.get(reader)
        return None if reads is None else reads.language

    def read_by(self, reader: Reader, language: Language) -> None:
        before = self._readers.get(reader)
        self.left_by(reader)
        captions = self._in[language]
        if not self._is_read(language):
            for turn in list(captions):
                self._happens(language, turn, NewReadersCame())
        if not self._is_read(language) or before is None:
            self._begin(language, self._on_their_way())
        self._is_read_on(language, ReaderCame())
        if (called_off := self._ends_reading_on.pop(language, None)) is not None:
            called_off()
        bubbles = _BubblesRead(reader) if before is None else before.bubbles
        if before is None:
            bubbles.follow(captions)
        else:
            unfinished_there = {turn for turn in captions if not is_written(self._progress(language, turn))}
            bubbles.reads_instead(language, before=before.language, still_to_come=unfinished_there)
            self._begin(language, bubbles.awaited)
        self._readers[reader] = _Reads(language, bubbles)
        self._bring_up_to_date(self._turns.in_order(captions), [language])

    def _begin(self, language: Language, turns: Iterable[TurnId]) -> None:
        for turn in turns:
            self._happens(language, turn, IsFollowed())

    def _happens(self, language: Language, turn: TurnId, happened: CaptionHappening) -> None:
        now = caption_life.after(self._in[language].get(turn), happened)
        if now is None:
            self._in[language].pop(turn, None)
        else:
            self._in[language][turn] = now

    def left_by(self, reader: Reader) -> None:
        reads = self._readers.pop(reader, None)
        if reads is not None and not self._is_read(reads.language):
            self._is_read_on(reads.language, LastReaderLeft())
            self._ends_reading_on[reads.language] = self._asks.after(
                _READ_ON_FOR_SECONDS, partial(self._is_read_on, reads.language, NobodyCameBack())
            )

    def _is_read_on(self, language: Language, happened: LanguageHappening) -> None:
        now = language_life.after(self._read_on.get(language), happened)
        if now is None:
            self._read_on.pop(language, None)
        else:
            self._read_on[language] = now

    def changed(self, turn: TurnId) -> None:
        if self._turns.now(turn) is None:
            for language in self._in:
                self._happens(language, turn, ItsTurnWent())
            for reads in self._readers.values():
                reads.bubbles.drop(turn)
            return
        for language in self._in:
            if self._is_read(language):
                self._begin(language, [turn])
        for reads in self._readers.values():
            reads.bubbles.follow([turn])
        self._bring_up_to_date([turn], self._in)

    def end(self) -> None:
        every = {turn for captions in self._in.values() for turn in captions}
        self._bring_up_to_date(self._turns.in_order(every), ())

    def _is_read(self, language: Language) -> bool:
        return language in self._read_on or any(each.language == language for each in self._readers.values())

    def _is_waited_for(self, turn: TurnId, language: Language) -> bool:
        return language in self._read_on or any(each.waits_for(turn, language) for each in self._readers.values())

    def _on_their_way(self) -> AbstractSet[TurnId]:
        coming = {
            turn
            for language, captions in self._in.items()
            if self._is_read(language)
            for turn, caption in captions.items()
            if (sentence := sentence_of(self._turns.now(turn))) is not None and is_coming(caption, sentence)
        }
        return coming.union(self._turns.still_changing())

    def _bring_up_to_date(self, turns: Sequence[TurnId], languages: Iterable[Language]) -> None:
        for language in languages:
            for turn in turns:
                self._caption(language, turn)
        for turn in turns:
            for reads in self._readers.values():
                reads.bubbles.show(turn, partial(self._bubble, turn), theirs=reads.language)

    def _caption(self, language: Language, turn: TurnId) -> None:
        sentence = sentence_of(self._turns.now(turn))
        if sentence is None:
            return
        self._happens(language, turn, IsSaidAs(sentence, language))
        if self._is_waited_for(turn, language) and not self._session.is_over:
            question = Question(sentence)
            self._happens(language, turn, IsWaitedFor(question))
            if asks(self._in[language].get(turn), question):
                self._ask(language, turn, question)

    def _ask(self, language: Language, turn: TurnId, question: Question) -> None:
        about = question.about

        def answered(words: str | Failed) -> None:
            if isinstance(words, Failed):
                nothing_came()
            else:
                self._learnt(language, turn, Came(about, words))

        def nothing_came() -> None:
            said_now = sentence_of(self._turns.now(turn))
            self._learnt(
                language, turn, NothingCame(question) if said_now is None else NothingCameThoughSaid(question, said_now)
            )

        request = ToTranslate(language, about.said, about.or_perhaps, about.before)
        self._asks.translated(request, answered, if_late=nothing_came)

    def _learnt(self, language: Language, turn: TurnId, happened: CaptionHappening) -> None:
        self._happens(language, turn, happened)
        if turn in self._in[language]:
            self._bring_up_to_date([turn], [language])

    def _progress(self, language: Language, turn: TurnId) -> Progress:
        now = self._turns.now(turn)
        sentence = sentence_of(now)
        progress = "on_its_way" if sentence is None else progress_of(self._in[language][turn], sentence)
        if self._session.is_over:
            return _once_it_is_over(progress)
        return "on_its_way" if may_still_change(now) else progress

    def _bubble(self, turn: TurnId, language: Language) -> Bubble | None:
        if (kept := self._in[language].get(turn)) is None:
            return None
        now, last, progress = self._turns.now(turn), last_in(kept), self._progress(language, turn)
        assert now is not None, "a Bubble goes with its turn"
        heard = words_of(now)
        since = None if last is None else said_since(last.of.said.words, now=heard)
        if last is None or since is None:
            return Bubble(turn, "", heard, progress)
        caption = f"{last.words} {since}".strip() + _doubt_about(now, progress)
        return Bubble(turn, caption, None if last.of.language == language else heard, progress)


def _once_it_is_over(progress: Progress) -> Progress:
    match progress:
        case "written":
            return "written"
        case "on_its_way" | "not_captioned":
            return "not_captioned"


def _doubt_about(turn: TurnNow, progress: Progress) -> str:
    match progress:
        case "written":
            return _NOT_SURE if is_in_doubt(turn) else ""
        case "on_its_way" | "not_captioned":
            return ""
