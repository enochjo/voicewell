import asyncio
import difflib
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

from voicewell.session.phones.captions.writer import Said, ToWrite, Writer
from voicewell.session.config import CaptionEntries
from voicewell.session.phones.messages import Bubble, BubbleGone, Corrected
from voicewell.session.voices import Merged
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import started

__all__ = ["Captions", "Show", "Turn"]

type Show = Callable[[str, Bubble | BubbleGone | Corrected], None]


@dataclass(frozen=True)
class Turn:
    id: int
    voice: int | None
    hearings: tuple[str, ...]
    settled: bool


class Captions:
    def __init__(self, writer: Writer, clock: Clock, entries: CaptionEntries, show: Show) -> None:
        self._writer = writer
        self._clock = clock
        self._entries = entries
        self._show = show
        self._in: dict[str, _InALanguage] = {}
        self._read: frozenset[str] = frozenset()
        self._turns: dict[int, Turn] = {}
        self._writing: set[asyncio.Task[None]] = set()

    def languages_are(self, read: frozenset[str], *, kept: frozenset[str]) -> None:
        self._read = read
        self._in = {language: self._in.get(language) or _InALanguage() for language in sorted(read | kept)}

    def shown_in(self, language: str) -> tuple[Bubble, ...]:
        return tuple(self._in[language].bubbles.values())

    def heard(self, turn: Turn) -> None:
        self._turns[turn.id] = turn
        for language in self._read:
            self._put(language, _on_its_way(turn))
            if turn.settled:
                writing = started(self._write(language, turn))
                self._writing.add(writing)
                writing.add_done_callback(self._writing.discard)

    def gone(self, turn: int) -> None:
        self._turns.pop(turn, None)
        for language, its in self._in.items():
            if its.bubbles.pop(turn, None) is not None:
                self._show(language, BubbleGone(turn))

    def joined(self, merges: Sequence[Merged]) -> None:
        for merged in merges:
            moved = {turn.id for turn in self._turns.values() if turn.voice == merged.voice}
            self._turns |= {turn: replace(self._turns[turn], voice=merged.into) for turn in moved}
            for language, its in self._in.items():
                now = tuple(replace(its.bubbles[turn], voice=merged.into) for turn in sorted(moved & its.bubbles.keys()))
                its.bubbles |= {bubble.id: bubble for bubble in now}
                if now:
                    self._show(language, Corrected(now, ()))

    def end(self) -> None:
        for writing in self._writing:
            writing.cancel()
        for language, its in self._in.items():
            for bubble in [bubble for bubble in its.bubbles.values() if bubble.speaking]:
                self._put(language, _not_written(bubble))

    async def all_written(self) -> None:
        if self._writing:
            await asyncio.wait(self._writing)

    async def _write(self, language: str, turn: Turn) -> None:
        assert turn.voice is not None, "a settled turn has a voice"
        request = ToWrite(language, turn.voice, _each_once(turn.hearings), self._before(language, turn))
        answer = asyncio.ensure_future(self._writer.write(request))
        limit = asyncio.ensure_future(self._clock.sleep(self._entries.time_limit_seconds))
        try:
            await asyncio.wait([answer, limit], return_when=asyncio.FIRST_COMPLETED)
            if not answer.done():
                self._answered(language, turn, None)
            self._answered(language, turn, await answer)
        finally:
            limit.cancel()
            answer.cancel()

    def _before(self, language: str, turn: Turn) -> tuple[Said, ...]:
        written = self._in[language].bubbles
        before = [each for each in self._turns.values() if each.id < turn.id and each.settled]
        return tuple(
            Said(each.voice or 0, " ".join(written[each.id].final if each.id in written else ()) or each.hearings[-1])
            for each in sorted(before, key=lambda each: each.id)[-self._entries.turns_before :]
        )

    def _answered(self, language: str, turn: Turn, caption: str | None) -> None:
        its = self._in.get(language)
        if its is None or (shown := its.bubbles.get(turn.id)) is None:
            return
        if caption is None:
            self._put(language, _not_written(shown))
        elif caption:
            as_heard = _alike(caption, turn.hearings[-1]) >= self._entries.as_heard_likeness
            self._put(
                language,
                replace(
                    shown,
                    final=tuple(caption.split()),
                    partial=(),
                    heard=() if as_heard else tuple(turn.hearings[-1].split()),
                    speaking=False,
                    not_translated=False,
                ),
            )
        else:
            del its.bubbles[turn.id]
            self._show(language, BubbleGone(turn.id))

    def _put(self, language: str, bubble: Bubble) -> None:
        self._in[language].bubbles[bubble.id] = bubble
        self._show(language, bubble)


@dataclass
class _InALanguage:
    bubbles: dict[int, Bubble] = field(default_factory=dict)


def _on_its_way(turn: Turn) -> Bubble:
    heard = tuple(turn.hearings[-1].split())
    return Bubble(turn.id, turn.voice, (), (), heard, speaking=True, not_translated=False)


def _not_written(bubble: Bubble) -> Bubble:
    return replace(bubble, speaking=False, not_translated=True)


def _each_once(hearings: Sequence[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(hearing for hearing in hearings if hearing))


def _alike(caption: str, hearing: str) -> float:
    return difflib.SequenceMatcher(None, _letters(caption), _letters(hearing), autojunk=False).ratio()


def _letters(text: str) -> str:
    return "".join(letter for letter in text.casefold() if unicodedata.category(letter)[0] in "LMN")
