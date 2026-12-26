from collections.abc import Callable
from dataclasses import dataclass

from voicewell.session.bubbles.asking import Asking
from voicewell.session.bubbles.bubble import BubbleGone, BubbleNow, BubblesChanged, BubblesCorrected, WordAt
from voicewell.session.bubbles.events import BubbleEvent
from voicewell.session.bubbles.identities import Identities
from voicewell.session.bubbles.punctuator import Punctuator
from voicewell.session.bubbles.target_language import BubblesIn, SharedByLanguages
from voicewell.session.bubbles.telling_language import GlotLid, LanguageTeller, load_glotlid
from voicewell.session.bubbles.translator import Translator
from voicewell.session.bubbles.writing import Writing
from voicewell.session.config import TranslationSection
from voicewell.session.transcript import SpeechMoved, TranscriptChange
from voicewell.session.watcher import Watcher
from voicewell.shared.clock import Clock

__all__ = [
    "BubbleEvent",
    "BubbleGone",
    "BubbleNow",
    "Bubbles",
    "BubblesChanged",
    "BubblesCorrected",
    "GlotLid",
    "Ports",
    "WordAt",
    "load_glotlid",
]


@dataclass(frozen=True)
class Ports:
    translator: Translator
    punctuator: Punctuator
    load_glotlid: Callable[[], GlotLid]
    clock: Clock


class Bubbles:
    def __init__(
        self,
        may_hear: frozenset[str],
        ports: Ports,
        entries: TranslationSection,
        watcher: Watcher[BubbleEvent],
        reader: Callable[[BubblesChanged | BubblesCorrected], None],
    ) -> None:
        self._reader = reader
        self._watcher = watcher
        self._asking = Asking(ports.translator, ports.clock, entries.time_limit_seconds, watcher)
        teller = LanguageTeller(may_hear, entries.shared_script_sureness, ports.load_glotlid)
        self._identities = Identities(teller, watcher)
        self._shared = SharedByLanguages(entries, self._identities, self._asking, Writing(ports.punctuator))
        self._in: dict[str, BubblesIn] = {}
        self._lines_heard: set[int] = set()

    def languages_are(self, spoken: frozenset[str], *, read: frozenset[str], kept: frozenset[str]) -> None:
        if spoken != self._identities.source_languages:
            for bubbles in self._in.values():
                bubbles.keep_languages()
            self._identities.source_languages = spoken
        for language, bubbles in self._in.items():
            if language not in read:
                bubbles.stop()
        self._in = {
            language: self._in.get(language) or BubblesIn(language, self._shared, self._show)
            for language in sorted(read | kept)
        }
        for language in read:
            self._in[language].read(self._lines_heard)

    def show_as_ended(self) -> None:
        for bubbles in self._in.values():
            bubbles.show_as_ended()

    def follow(self, change: TranscriptChange) -> None:
        self._correct(change.moved)
        for line in change.lines:
            if line.texts:
                self._lines_heard.add(line.id)
            else:
                self._lines_heard.discard(line.id)
                self._identities.taken_back(line.id)
            for bubbles in self._in.values():
                bubbles.heard(line, late=line.said_at < change.final_to)
        for bubbles in self._in.values():
            bubbles.heard_to(change.heard_to)

    def shown_in(self, language: str) -> tuple[BubbleNow, ...]:
        return self._in[language].now()

    async def translated_everything(self) -> None:
        await self._asking.all_answered()

    def _correct(self, moves: tuple[SpeechMoved, ...]) -> None:
        changed: dict[str, dict[int, BubbleNow | BubbleGone]] = {language: {} for language in self._in}
        for moved in moves:
            for language, bubbles in self._in.items():
                changed[language] |= bubbles.given(moved)
        for language, each in changed.items():
            if each:
                now = tuple(bubble for bubble in each.values() if isinstance(bubble, BubbleNow))
                gone = tuple(BubbleGone(id, _part_of(id, each)) for id in each if isinstance(each[id], BubbleGone))
                self._show(BubblesCorrected(language, now, gone))

    def _show(self, told: BubblesChanged | BubblesCorrected) -> None:
        self._watcher.saw(told)
        self._reader(told)


def _part_of(id: int, changed: dict[int, BubbleNow | BubbleGone]) -> int:
    while isinstance(bubble := changed[id], BubbleGone):
        id = bubble.into
    return id
