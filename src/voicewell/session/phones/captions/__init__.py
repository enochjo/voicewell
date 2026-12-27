import asyncio
import difflib
import itertools
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from voicewell.session.config import CaptionEntries
from voicewell.session.phones.captions.writer import Said, ToWrite, Writer, Written
from voicewell.session.phones.messages import Bubble, BubbleGone, Corrected
from voicewell.session.voices import Merged
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import first_done, started

__all__ = ["Captions", "OpenTurn", "SettledTurn", "Show", "Turn"]

_NOT_SURE = "(?)"

type Show = Callable[[str, Bubble | BubbleGone | Corrected], None]


@dataclass(frozen=True)
class OpenTurn:
    id: int
    voice: int | None
    words: str


@dataclass(frozen=True)
class SettledTurn:
    id: int
    voice: int
    words: str
    other_hearings: tuple[str, ...]

    @property
    def hearings(self) -> tuple[str, ...]:
        return (*self.other_hearings, self.words)


type Turn = OpenTurn | SettledTurn


class Captions:
    def __init__(self, writer: Writer, clock: Clock, entries: CaptionEntries, *, show: Show) -> None:
        self._writer = writer
        self._clock = clock
        self._entries = entries
        self._show = show
        self._in: dict[str, _InALanguage] = {}
        self._read: frozenset[str] = frozenset()
        self._turns: dict[int, Turn] = {}
        self._writing: set[asyncio.Task[None]] = set()

    def languages_are(self, read: frozenset[str], *, kept: frozenset[str]) -> None:
        begun, left, self._read = read - self._read, self._read - read, read
        unfinished = self._unfinished()
        for language in left:
            for turn in unfinished:
                if isinstance(turn, OpenTurn) and (shown := self._in[language].bubbles.get(turn.id)) is not None:
                    self._put(language, _not_written(shown))
        self._in = {language: self._in.get(language) or _InALanguage() for language in sorted(read | kept)}
        for language in begun:
            for turn in unfinished:
                self._follow(language, turn)

    def shown_in(self, language: str) -> tuple[Bubble, ...]:
        return tuple(self._in[language].bubbles.values())

    def heard(self, turn: Turn) -> None:
        self._turns[turn.id] = turn
        for language in self._read:
            self._follow(language, turn)

    def _follow(self, language: str, turn: Turn) -> None:
        self._put(language, _on_its_way(turn, self._in[language].bubbles.get(turn.id)))
        if isinstance(turn, SettledTurn):
            writing = started(self._write(language, turn))
            self._writing.add(writing)
            writing.add_done_callback(self._writing.discard)

    def _unfinished(self) -> Sequence[Turn]:
        on_their_way = {bubble.id for its in self._in.values() for bubble in its.bubbles.values() if bubble.speaking}
        return tuple(self._turns[turn] for turn in sorted(on_their_way & self._turns.keys()))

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
                now = tuple(
                    replace(its.bubbles[turn], voice=merged.into) for turn in sorted(moved & its.bubbles.keys())
                )
                its.bubbles |= {bubble.id: bubble for bubble in now}
                if now:
                    self._show(language, Corrected(now))

    def end(self) -> None:
        for writing in self._writing:
            writing.cancel()
        for language, its in self._in.items():
            for bubble in [bubble for bubble in its.bubbles.values() if bubble.speaking]:
                self._put(language, _not_written(bubble))

    async def all_written(self) -> None:
        if self._writing:
            await asyncio.wait(self._writing)

    async def _write(self, language: str, turn: SettledTurn) -> None:
        request = ToWrite(language, turn.voice, _each_once(turn.hearings), self._before(language, turn))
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
        its, now = self._in.get(language), self._turns.get(turn.id, turn)
        shown = None if its is None else its.bubbles.get(turn.id)
        settled = isinstance(now, SettledTurn)
        heard_again = isinstance(now, SettledTurn) and now.hearings != turn.hearings
        if its is None or shown is None or heard_again:
            return
        if written is None:
            self._put(language, _not_written(shown))
        elif written.caption:
            its.meant[turn.id] = written.english
            heard = now.words
            as_heard = settled and _alike(written.caption, hearing=heard) >= self._entries.as_heard_likeness
            self._put(
                language,
                replace(
                    shown,
                    final=(*written.caption.split(), *self._doubt(turn)),
                    heard=() if as_heard else tuple(heard.split()),
                    speaking=not settled,
                    not_captioned=False,
                ),
            )
        else:
            del its.bubbles[turn.id]
            self._show(language, BubbleGone(turn.id))

    def _doubt(self, turn: SettledTurn) -> tuple[str, ...]:
        with_words = [hearing for hearing in turn.hearings if hearing]
        agree = (_alike(one, hearing=other) for one, other in itertools.combinations(with_words, 2))
        return () if max(agree, default=0.0) >= self._entries.sure_likeness else (_NOT_SURE,)

    def _put(self, language: str, bubble: Bubble) -> None:
        self._in[language].bubbles[bubble.id] = bubble
        self._show(language, bubble)


class _InALanguage:
    def __init__(self) -> None:
        self.bubbles: dict[int, Bubble] = {}
        self.meant: dict[int, str] = {}


def _on_its_way(turn: Turn, shown: Bubble | None) -> Bubble:
    heard = tuple(turn.words.split())
    written = () if shown is None else shown.final
    return Bubble(turn.id, turn.voice, written, heard, speaking=True, not_captioned=False)


def _not_written(bubble: Bubble) -> Bubble:
    return replace(bubble, speaking=False, not_captioned=True)


def _each_once(hearings: Sequence[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(hearing for hearing in hearings if hearing))


def _alike(caption: str, *, hearing: str) -> float:
    return difflib.SequenceMatcher(None, _letters(caption), _letters(hearing), autojunk=False).ratio()


def _letters(text: str) -> str:
    return "".join(letter for letter in text if unicodedata.category(letter)[0] in "LMN")
