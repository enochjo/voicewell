import asyncio
import difflib
import itertools
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Protocol

from voicewell.session.config import CaptionEntries
from voicewell.session.phones.captions.writer import Said, ToWrite, Writer, Written
from voicewell.session.phones.messages import Bubble, BubbleGone
from voicewell.session.voices import Merged
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import first_done, started

__all__ = ["Captions", "OpenTurn", "Reader", "SettledTurn", "Turn"]

_NOT_SURE = "(?)"
_READ_ON_FOR = timedelta(minutes=1)


class Reader(Protocol):
    def show(self, told: Bubble | BubbleGone) -> None: ...


@dataclass(frozen=True)
class OpenTurn:
    id: int
    voice: int | None
    words: str


@dataclass(frozen=True)
class SettledTurn:
    id: int
    voice: int
    hearings: tuple[str, ...]

    @property
    def words(self) -> str:
        return self.hearings[-1]


type Turn = OpenTurn | SettledTurn


class Captions:
    def __init__(self, writer: Writer, clock: Clock, entries: CaptionEntries) -> None:
        self._writer = writer
        self._clock = clock
        self._entries = entries
        self._readers: dict[Reader, str] = {}
        self._read_on_until: dict[str, datetime] = {}
        self._written_in: frozenset[str] = frozenset()
        self._in: dict[str, _InALanguage] = {}
        self._turns: dict[int, Turn] = {}
        self._writing: set[asyncio.Task[None]] = set()

    def language_of(self, reader: Reader) -> str | None:
        return self._readers.get(reader)

    def read_by(self, reader: Reader, language: str) -> tuple[Bubble, ...]:
        self._readers[reader] = language
        self._follow_readers()
        return tuple(_bubble(self._turns[turn], caption) for turn, caption in self._in[language].captions.items())

    def left_by(self, reader: Reader) -> None:
        language = self._readers.pop(reader, None)
        if language is not None:
            self._read_on_until[language] = self._clock.now() + _READ_ON_FOR
        self._follow_readers()

    def _follow_readers(self) -> None:
        now = self._clock.now()
        read = frozenset(self._readers.values())
        read |= {language for language, until in self._read_on_until.items() if now < until}
        begun, left, self._written_in = read - self._written_in, self._written_in - read, read
        unfinished = self._unfinished()
        for language in left:
            for turn in unfinished:
                caption = self._in[language].captions.get(turn.id)
                if isinstance(turn, OpenTurn) and caption is not None:
                    self._put(language, turn, _not_written(caption))
        self._in = {
            language: self._in.get(language) or _InALanguage() for language in sorted(read | self._read_on_until.keys())
        }
        for language in begun:
            for turn in unfinished:
                self._follow(language, turn)

    def heard(self, turn: Turn) -> None:
        self._follow_readers()
        self._turns[turn.id] = turn
        for language in self._written_in:
            self._follow(language, turn)

    def _follow(self, language: str, turn: Turn) -> None:
        before = self._in[language].captions.get(turn.id)
        words = "" if before is None else before.words
        self._put(language, turn, _Caption(words, _Progress.ON_ITS_WAY, as_heard=False))
        if isinstance(turn, SettledTurn):
            writing = started(self._write(language, turn))
            self._writing.add(writing)
            writing.add_done_callback(self._writing.discard)

    def _unfinished(self) -> Sequence[Turn]:
        on_their_way = {
            turn
            for its in self._in.values()
            for turn, caption in its.captions.items()
            if caption.progress is _Progress.ON_ITS_WAY
        }
        return tuple(self._turns[turn] for turn in sorted(on_their_way))

    def gone(self, turn: int) -> None:
        self._turns.pop(turn, None)
        for language in self._in:
            self._take_back(language, turn)

    def joined(self, merges: Sequence[Merged]) -> None:
        for merged in merges:
            self._turns |= {
                turn.id: replace(turn, voice=merged.into) for turn in self._turns.values() if turn.voice == merged.voice
            }

    def end(self) -> None:
        for writing in self._writing:
            writing.cancel()
        for language, its in self._in.items():
            for turn, caption in its.captions.items():
                if caption.progress is _Progress.ON_ITS_WAY:
                    self._put(language, self._turns[turn], _not_written(caption))

    async def all_written(self) -> None:
        if self._writing:
            await asyncio.wait(self._writing)

    async def _write(self, language: str, turn: SettledTurn) -> None:
        request = ToWrite(language, turn.voice, tuple(dict.fromkeys(turn.hearings)), self._before(language, turn))
        answer = started(self._writer.write(request))
        try:
            await first_done(answer, self._clock.sleep(self._entries.time_limit_seconds))
            if not answer.done():
                self._answered(language, turn, None)
            self._answered(language, turn, await answer)
        finally:
            answer.cancel()

    def _before(self, language: str, turn: SettledTurn) -> tuple[Said, ...]:
        meant = self._in[language].meant
        before = [each for each in self._turns.values() if isinstance(each, SettledTurn) and each.id < turn.id]
        return tuple(
            Said(each.voice, meant.get(each.id) or each.words)
            for each in sorted(before, key=lambda each: each.id)[-self._entries.turns_before :]
        )

    def _answered(self, language: str, turn: SettledTurn, written: Written | None) -> None:
        its = self._in.get(language)
        caption = None if its is None else its.captions.get(turn.id)
        if its is None or caption is None:
            return
        now = self._turns[turn.id]
        settled = isinstance(now, SettledTurn)
        if isinstance(now, SettledTurn) and now.hearings != turn.hearings:
            return
        if written is None:
            self._put(language, now, _not_written(caption))
        elif written.caption:
            its.meant[turn.id] = written.english
            as_heard = settled and _alike(written.caption, hearing=now.words) >= self._entries.as_heard_likeness
            progress = _Progress.WRITTEN if settled else _Progress.ON_ITS_WAY
            words = f"{written.caption}{self._doubt(turn)}"
            self._put(language, now, _Caption(words, progress, as_heard=as_heard))
        else:
            self._take_back(language, turn.id)

    def _doubt(self, turn: SettledTurn) -> str:
        agree = (_alike(one, hearing=other) for one, other in itertools.combinations(turn.hearings, 2))
        return "" if max(agree, default=0.0) >= self._entries.sure_likeness else f" {_NOT_SURE}"

    def _put(self, language: str, turn: Turn, caption: "_Caption") -> None:
        self._in[language].captions[turn.id] = caption
        self._show(language, _bubble(turn, caption))

    def _take_back(self, language: str, turn: int) -> None:
        if self._in[language].captions.pop(turn, None) is not None:
            self._show(language, BubbleGone(turn))

    def _show(self, language: str, told: Bubble | BubbleGone) -> None:
        for reader, reads in self._readers.items():
            if reads == language:
                reader.show(told)


class _Progress(Enum):
    ON_ITS_WAY = auto()
    WRITTEN = auto()
    NOT_WRITTEN = auto()


@dataclass(frozen=True)
class _Caption:
    words: str
    progress: _Progress
    as_heard: bool


class _InALanguage:
    def __init__(self) -> None:
        self.captions: dict[int, _Caption] = {}
        self.meant: dict[int, str] = {}


def _bubble(turn: Turn, caption: _Caption) -> Bubble:
    return Bubble(
        turn.id,
        turn.voice,
        tuple(caption.words.split()),
        () if caption.as_heard else tuple(turn.words.split()),
        speaking=caption.progress is _Progress.ON_ITS_WAY,
        not_captioned=caption.progress is _Progress.NOT_WRITTEN,
    )


def _not_written(caption: _Caption) -> _Caption:
    return replace(caption, progress=_Progress.NOT_WRITTEN)


def _alike(caption: str, *, hearing: str) -> float:
    return difflib.SequenceMatcher(None, _letters(caption), _letters(hearing), autojunk=False).ratio()


def _letters(text: str) -> str:
    return "".join(letter for letter in text if unicodedata.category(letter)[0] in "LMN")
