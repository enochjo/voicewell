from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Protocol

from voicewell.session.messages import Bubble, BubbleGone, Progress
from voicewell.session.turns import Settled, StillSaid, Turns
from voicewell.session.writer import ToTranslate, Writer
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import Work, first_done, started

__all__ = ["Captions", "Reader"]

_NOT_SURE = " (?)"
_TIME_LIMIT_SECONDS = 8.0
_READ_ON_FOR = timedelta(minutes=1)


class Reader(Protocol):
    def tell(self, message: Bubble | BubbleGone) -> None: ...


@dataclass(frozen=True)
class _Caption:
    of: Settled | None
    words: str
    progress: Progress


_NOTHING_YET = _Caption(None, "", "on_its_way")


class Captions:
    def __init__(self, writer: Writer, clock: Clock, *, turns: Turns, work: Work) -> None:
        self._writer = writer
        self._clock = clock
        self._turns = turns
        self._work = work
        self._readers: dict[Reader, str] = {}
        self._read_on_until: dict[str, datetime] = {}
        self._in: dict[str, dict[int, _Caption]] = {}

    def language_of(self, reader: Reader) -> str | None:
        return self._readers.get(reader)

    def read_by(self, reader: Reader, language: str) -> None:
        before = self._readers.get(reader)
        is_new = not self._is_read(language)
        self.left_by(reader)
        self._readers[reader] = language
        captions = self._in.setdefault(language, {})
        unfinished = () if before is None else self._on_their_way(before)
        to_caption = {*unfinished}
        if is_new:
            read = [each for each in self._in if self._is_read(each)]
            to_caption.update(captions, self._turns.still_changing(), *map(self._on_their_way, read))
        for turn in sorted(to_caption):
            self._caption(language, turn)
        for turn in tuple(captions) if before is None else unfinished:
            reader.tell(self._told_of(language, turn))

    def left_by(self, reader: Reader) -> None:
        language = self._readers.pop(reader, None)
        if language is not None:
            self._read_on_until[language] = self._clock.now() + _READ_ON_FOR

    def _is_read(self, language: str) -> bool:
        read_on_until = self._read_on_until.get(language)
        return language in self._readers.values() or (read_on_until is not None and self._clock.now() < read_on_until)

    def changed(self, turn: int) -> None:
        if self._turns.now(turn) is None:
            shown_in = [captions for captions in self._in.values() if turn in captions]
            for captions in shown_in:
                del captions[turn]
            for reader in self._readers if shown_in else ():
                reader.tell(BubbleGone(turn))
            return
        for language in self._in:
            if self._is_read(language):
                self._caption(language, turn)
                self._show(language, turn)

    def end(self) -> None:
        for language, captions in self._in.items():
            for turn in captions:
                if self._progress(language, turn) == "not_captioned":
                    self._show(language, turn)

    def _caption(self, language: str, turn: int) -> None:
        captions, now = self._in[language], self._turns.now(turn)
        was = captions.setdefault(turn, _NOTHING_YET)
        if not isinstance(now, Settled):
            return
        if now.language == language:
            captions[turn] = _Caption(now, now.said.words, "written")
        elif was.of is None or not was.of.same_words_as(now) or was.progress == "not_captioned":
            captions[turn] = replace(was, of=now, progress="on_its_way")
            self._work.start(self._translate(language, turn, now))

    async def _translate(self, language: str, turn: int, asked: Settled) -> None:
        answer = started(self._writer.translated(ToTranslate(language, asked.said, asked.or_perhaps, asked.before)))
        try:
            await first_done(answer, self._clock.sleep(_TIME_LIMIT_SECONDS))
            if not answer.done():
                self._answered(language, turn, asked, translated=None)
            self._answered(language, turn, asked, translated=await answer)
        finally:
            answer.cancel()

    def _answered(self, language: str, turn: int, asked: Settled, *, translated: str | None) -> None:
        caption = self._in[language].get(turn)
        if caption is not None and caption.of is not None and caption.of.same_words_as(asked):
            self._in[language][turn] = _Caption(asked, translated or "", "written" if translated else "not_captioned")
            self._show(language, turn)

    def _on_their_way(self, language: str) -> Sequence[int]:
        return [turn for turn in self._in[language] if self._progress(language, turn) == "on_its_way"]

    def _progress(self, language: str, turn: int) -> Progress:
        settled = isinstance(self._turns.now(turn), Settled)
        progress = self._in[language][turn].progress if settled else "on_its_way"
        return "not_captioned" if self._work.stopped and progress == "on_its_way" else progress

    def _told_of(self, language: str, turn: int) -> Bubble:
        now = self._turns.now(turn)
        assert now is not None, "a caption goes with its turn"
        caption, progress = self._in[language][turn].words, self._progress(language, turn)
        if isinstance(now, StillSaid):
            return Bubble(turn, caption, now.words, progress)
        in_doubt = _NOT_SURE if caption and not now.sure else ""
        return Bubble(turn, caption + in_doubt, None if now.language == language else now.said.words, progress)

    def _show(self, language: str, turn: int) -> None:
        for reader, reads in self._readers.items():
            if reads == language:
                reader.tell(self._told_of(language, turn))
