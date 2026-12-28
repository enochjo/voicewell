import asyncio
import difflib
import itertools
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Protocol

from voicewell.session.captions.writer import Said, ToWrite, Writer, Written
from voicewell.session.messages import Bubble, BubbleGone
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import first_done, started

__all__ = ["TURNS_BEFORE", "Captions", "Reader"]

_NOT_SURE = " (?)"
TURNS_BEFORE = 12
_TIME_LIMIT_SECONDS = 8.0
_AS_HEARD_LIKENESS = 0.5
_SURE_LIKENESS = 0.7
_READ_ON_FOR = timedelta(minutes=1)


class Reader(Protocol):
    def tell(self, message: Bubble | BubbleGone) -> None: ...


@dataclass(frozen=True)
class _Turn:
    id: int
    words: str
    other_hearings: tuple[str, ...]
    settled: bool


class Captions:
    def __init__(self, writer: Writer, clock: Clock, *, who_said: Callable[[int], int | None]) -> None:
        self._who_said = who_said
        self._writer = writer
        self._clock = clock
        self._readers: dict[Reader, str] = {}
        self._read_on_until: dict[str, datetime] = {}
        self._in: dict[str, dict[int, _Caption]] = {}
        self._turns: dict[int, _Turn] = {}
        self._writing: set[asyncio.Task[None]] = set()

    def language_of(self, reader: Reader) -> str | None:
        return self._readers.get(reader)

    def read_by(self, reader: Reader, language: str) -> None:
        before = self._readers.get(reader)
        is_new = not self._is_read(language)
        self.left_by(reader)
        self._readers[reader] = language
        captions = self._in.setdefault(language, {})
        if is_new:
            for turn in self._unfinished():
                self._follow(language, turn)
        for shown in tuple(captions) if before is None else self._on_their_way_in(before):
            reader.tell(self._told_of(language, shown))

    def left_by(self, reader: Reader) -> None:
        language = self._readers.pop(reader, None)
        if language is not None:
            self._read_on_until[language] = self._clock.now() + _READ_ON_FOR

    def _is_read(self, language: str) -> bool:
        read_on_until = self._read_on_until.get(language)
        return language in self._readers.values() or (read_on_until is not None and self._clock.now() < read_on_until)

    def heard(self, turn: int, words: str, other_hearings: tuple[str, ...], *, settled: bool) -> None:
        now = self._turns[turn] = _Turn(turn, words, other_hearings, settled)
        for language in self._in:
            if self._is_read(language):
                self._follow(language, now)

    def _follow(self, language: str, turn: _Turn) -> None:
        before = self._in[language].get(turn.id, _NOTHING_YET)
        self._put(language, turn, replace(before, progress=_Progress.ON_ITS_WAY, as_heard=False))
        if turn.settled:
            writing = started(self._write(language, turn))
            self._writing.add(writing)
            writing.add_done_callback(self._writing.discard)

    def _unfinished(self) -> Sequence[_Turn]:
        on_their_way = {
            turn for language in self._in if self._is_read(language) for turn in self._on_their_way_in(language)
        }
        return tuple(self._turns[turn] for turn in sorted(on_their_way))

    def _on_their_way_in(self, language: str) -> Sequence[int]:
        return [turn for turn, caption in self._in[language].items() if caption.progress is _Progress.ON_ITS_WAY]

    def gone(self, turn: int) -> None:
        self._turns.pop(turn, None)
        for language in self._in:
            self._take_back(language, turn)

    def end(self) -> None:
        for writing in self._writing:
            writing.cancel()
        for language, captions in self._in.items():
            for turn in self._on_their_way_in(language):
                self._put(language, self._turns[turn], _not_written(captions[turn]))

    async def all_written(self) -> None:
        if self._writing:
            await asyncio.wait(self._writing)

    async def _write(self, language: str, turn: _Turn) -> None:
        request = ToWrite(
            language,
            self._who_said(turn.id),
            turn.words,
            tuple(each for each in dict.fromkeys(turn.other_hearings) if each != turn.words),
            self._before(language, turn),
        )
        answer = started(self._writer.write(request))
        try:
            await first_done(answer, self._clock.sleep(_TIME_LIMIT_SECONDS))
            if not answer.done():
                self._answered(language, turn, None)
            self._answered(language, turn, await answer)
        finally:
            answer.cancel()

    def _before(self, language: str, turn: _Turn) -> tuple[Said, ...]:
        captions = self._in[language]
        before = [each for each in self._turns.values() if each.settled and each.id < turn.id]
        return tuple(
            Said(self._who_said(each.id), captions.get(each.id, _NOTHING_YET).meant or each.words)
            for each in sorted(before, key=lambda each: each.id)[-TURNS_BEFORE:]
        )

    def _answered(self, language: str, turn: _Turn, written: Written | None) -> None:
        caption = self._in[language].get(turn.id)
        if caption is None:
            return
        now = self._turns[turn.id]
        if now.settled and now != turn:
            return
        if written is None:
            self._put(language, now, _not_written(caption))
        elif written.caption:
            as_heard = now.settled and _alike(written.caption, hearing=now.words) >= _AS_HEARD_LIKENESS
            progress = _Progress.WRITTEN if now.settled else _Progress.ON_ITS_WAY
            words = written.caption + self._doubt(turn)
            self._put(language, now, _Caption(words, written.english, progress, as_heard))
        else:
            self._take_back(language, turn.id)

    def _doubt(self, turn: _Turn) -> str:
        agree = (
            _alike(one, hearing=other) for one, other in itertools.combinations((*turn.other_hearings, turn.words), 2)
        )
        return "" if max(agree, default=0.0) >= _SURE_LIKENESS else _NOT_SURE

    def _put(self, language: str, turn: _Turn, caption: "_Caption") -> None:
        self._in[language][turn.id] = caption
        self._show(language, turn.id)

    def _told_of(self, language: str, turn: int) -> Bubble | BubbleGone:
        caption = self._in[language].get(turn)
        if caption is None:
            return BubbleGone(turn)
        return Bubble(
            turn,
            self._who_said(turn),
            caption.words,
            "" if caption.as_heard else self._turns[turn].words,
            speaking=caption.progress is _Progress.ON_ITS_WAY,
            not_captioned=caption.progress is _Progress.NOT_WRITTEN,
        )

    def _take_back(self, language: str, turn: int) -> None:
        if self._in[language].pop(turn, None) is not None:
            self._show(language, turn)

    def _show(self, language: str, turn: int) -> None:
        for reader, reads in self._readers.items():
            if reads == language:
                reader.tell(self._told_of(language, turn))


class _Progress(Enum):
    ON_ITS_WAY = auto()
    WRITTEN = auto()
    NOT_WRITTEN = auto()


@dataclass(frozen=True)
class _Caption:
    words: str
    meant: str
    progress: _Progress
    as_heard: bool


_NOTHING_YET = _Caption("", "", _Progress.ON_ITS_WAY, as_heard=False)


def _not_written(caption: _Caption) -> _Caption:
    return replace(caption, progress=_Progress.NOT_WRITTEN)


def _alike(caption: str, *, hearing: str) -> float:
    return difflib.SequenceMatcher(None, _letters(caption), _letters(hearing), autojunk=False).ratio()


def _letters(text: str) -> str:
    return "".join(letter for letter in text if unicodedata.category(letter)[0] in "LMN")
