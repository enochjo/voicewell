"""Bubbles: what every reader sees of what is said. Each Bubble is in one language: shown as heard to readers of it, and to
every reader when no Phone speaks it; translated clause by clause into every other Target language. It follows the
Transcript, and tells each Bubble as it changes, in each language read. Nothing waits on a translation that is out."""

from collections.abc import Callable

from voicewell.session.bubbles.asking import Asking
from voicewell.session.bubbles.bubble import BubbleGone, BubbleNow, BubblesChanged, WordAt
from voicewell.session.bubbles.events import BubbleEvent
from voicewell.session.bubbles.identities import Identities
from voicewell.session.bubbles.target_language import BubblesIn
from voicewell.session.bubbles.telling_language import LanguageTeller
from voicewell.session.bubbles.translator import Translator
from voicewell.session.config import TranslationSection
from voicewell.session.transcript import SpeechMoved, TranscriptChange
from voicewell.session.watcher import Watcher
from voicewell.shared.clock import Clock

__all__ = [
    "BubbleEvent",
    "BubbleNow",
    "Bubbles",
    "BubblesChanged",
    "WordAt",
]


class Bubbles:
    """The Bubbles of one session that may hear the languages `may_hear`, each change told to `show`, just after whoever
    watches. A Bubble holds one person's speech until they pause or it runs its longest, and is translated per Target
    language read, one finished clause at a time, a failed or late translation showing nothing."""

    def __init__(
        self,
        may_hear: frozenset[str],
        translator: Translator,
        clock: Clock,
        entries: TranslationSection,
        show: Callable[[BubblesChanged], None],
        watcher: Watcher,
    ) -> None:
        self._entries = entries
        self._show_to_readers = show
        self._watcher = watcher
        # Shared by every Target language.
        self._asking = Asking(translator, clock, entries.time_limit_seconds, watcher)
        self._identities = Identities(LanguageTeller(may_hear, entries.shared_script_sureness), watcher)
        # The Bubbles of each Target language read, or kept to be read again.
        self._in: dict[str, BubblesIn] = {}
        # Every line with words heard so far, by id, which a Target language newly read never shows.
        self._lines_heard: set[int] = set()

    def languages_are(self, spoken: frozenset[str], read: frozenset[str], kept: frozenset[str]) -> None:
        """From now on the Source languages are `spoken`, though a Bubble begun before keeps the one it was told, and Bubbles
        show in those `read` alone. One newly read shows only speech from now on; but one `kept`, its earlier Bubbles too."""
        if spoken != self._identities.source_languages:
            for bubbles in self._in.values():
                bubbles.keep_languages()
            self._identities.source_languages = spoken
        for language, bubbles in self._in.items():
            if language not in read:
                bubbles.stop()
        # In one order every time, so the same session asks for the same translations in the same order.
        self._in = {
            language: self._in.get(language)
            or BubblesIn(language, self._entries, self._identities, self._asking, self._show)
            for language in sorted(read | kept)
        }
        for language in read:
            self._in[language].read(self._lines_heard)

    def follow(self, change: TranscriptChange) -> None:
        """Shows what the Transcript changed: what it moved as one correction in each language, then each line, then the end of
        each Bubble whose person has paused long enough by how far the session has heard."""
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
        """Every Bubble in `language` as it shows now, in the order they began. `language` must already be read."""
        return self._in[language].now()

    async def translated_everything(self) -> None:
        """Returns once every translation asked for so far, and every one asked for again as they answered, has
        answered or been given up, its Bubble shown."""
        await self._asking.all_answered()

    def _correct(self, moves: tuple[SpeechMoved, ...]) -> None:
        """Shows, in each language, each Bubble any of `moves` changed as it is after them all."""
        changed: dict[str, dict[int, BubbleNow | BubbleGone]] = {language: {} for language in self._in}
        for moved in moves:
            for language, bubbles in self._in.items():
                changed[language] |= bubbles.given(moved)
        for language, each in changed.items():
            if each:
                now = tuple(bubble for bubble in each.values() if isinstance(bubble, BubbleNow))
                gone = tuple(BubbleGone(id, _part_of(id, each)) for id in each if isinstance(each[id], BubbleGone))
                self._show(BubblesChanged(language, now, gone, correction=True))

    def _show(self, changed: BubblesChanged) -> None:
        self._watcher.saw(changed)
        self._show_to_readers(changed)


def _part_of(id: int, changed: dict[int, BubbleNow | BubbleGone]) -> int:
    """The Bubble that the Bubble `id`, gone, is part of after every move, as the one it joined may have joined another."""
    while isinstance(bubble := changed[id], BubbleGone):
        assert bubble.into is not None, "a move takes back no word"
        id = bubble.into
    return id
