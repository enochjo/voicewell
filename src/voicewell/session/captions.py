from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Protocol

from voicewell.session.messages import Bubble, BubbleGone, Progress
from voicewell.session.spoken_words import said_since
from voicewell.session.turns import Settled, StillSaid, Turns
from voicewell.session.writer import ToTranslate, Writer, answer_to
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import Work

__all__ = ["Captions", "Reader"]

_NOT_SURE = " (?)"
_READ_ON_FOR = timedelta(minutes=1)


class Reader(Protocol):
    def tell(self, message: Bubble | BubbleGone) -> None: ...


@dataclass(frozen=True)
class _Written:
    words: str
    of: Settled


@dataclass(frozen=True)
class _Caption:
    asked: Settled | None
    stands: _Written | None
    progress: Progress


_NOTHING_YET = _Caption(None, None, "on_its_way")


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
        for language in self._in:
            for turn in self._on_their_way(language):
                self._show(language, turn)

    def _caption(self, language: str, turn: int) -> None:
        captions, now = self._in[language], self._turns.now(turn)
        was = captions.setdefault(turn, _NOTHING_YET)
        if not isinstance(now, Settled):
            return
        failed_before_more_was_said = was.progress == "not_captioned" and was.asked and was.asked.end != now.end
        if now.language == language:
            captions[turn] = _Caption(now, _Written(now.said.words, now), "written")
        elif was.asked is None or not was.asked.same_words_as(now) or failed_before_more_was_said:
            captions[turn] = replace(was, asked=now, progress="on_its_way")
            self._work.start(self._translate(language, turn, now))

    async def _translate(self, language: str, turn: int, asked: Settled) -> None:
        translated = await answer_to(
            self._writer.translated(ToTranslate(language, asked.said, asked.or_perhaps, asked.before)),
            self._clock,
            if_late=lambda: self._answered(language, turn, asked, translated=None),
        )
        self._answered(language, turn, asked, translated=translated)

    def _answered(self, language: str, turn: int, asked: Settled, *, translated: str | None) -> None:
        caption = self._in[language].get(turn)
        if caption is not None and caption.asked is not None and caption.asked.same_words_as(asked):
            stands = _Written(translated, asked) if translated else None
            self._in[language][turn] = _Caption(asked, stands, "written" if stands else "not_captioned")
            self._show(language, turn)

    def _on_their_way(self, language: str) -> Sequence[int]:
        changing = set(self._turns.still_changing())
        captions = self._in[language].items()
        return [turn for turn, caption in captions if turn in changing or caption.progress == "on_its_way"]

    def _progress(self, language: str, turn: int) -> Progress:
        now, progress = self._turns.now(turn), self._in[language][turn].progress
        if not isinstance(now, Settled) or progress == "on_its_way":
            return "not_captioned" if self._work.stopped else "on_its_way"
        return "on_its_way" if now.may_change and not self._work.stopped else progress

    def _told_of(self, language: str, turn: int) -> Bubble:
        now, stands, progress = self._turns.now(turn), self._in[language][turn].stands, self._progress(language, turn)
        assert now is not None, "a caption goes with its turn"
        heard = now.words if isinstance(now, StillSaid) else now.said.words
        since = None if stands is None else said_since(stands.of.said.words, now=heard)
        if stands is None or since is None:
            return Bubble(turn, "", heard, progress)
        in_doubt = progress == "written" and isinstance(now, Settled) and not now.sure
        caption = f"{stands.words} {since}".strip() + (_NOT_SURE if in_doubt else "")
        return Bubble(turn, caption, None if stands.of.language == language else heard, progress)

    def _show(self, language: str, turn: int) -> None:
        for reader, reads in self._readers.items():
            if reads == language:
                reader.tell(self._told_of(language, turn))
