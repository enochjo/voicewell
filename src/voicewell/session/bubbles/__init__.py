"""Bubbles: what every reader sees of the speech heard. Each Bubble is in one language: shown as heard to readers of
it, and to every reader when no Phone speaks it; translated clause by clause into every other Target language. It is
handed each voice's unfinished speech as it changes and which Target languages are read, and answers with each Bubble
as it changes, in each of them. Nothing waits on a translation that is out."""

import math
from collections.abc import Callable, Iterable

from voicewell.session.bubbles.asking import Asking
from voicewell.session.bubbles.bubble import BubbleGone, BubbleNow, Speech
from voicewell.session.bubbles.identities import Identities
from voicewell.session.bubbles.target_language import BubblesIn
from voicewell.session.bubbles.translator import Translator
from voicewell.session.config import TranslationSection
from voicewell.session.trace import Recorder
from voicewell.shared.clock import Clock

__all__ = [
    "BubbleGone",
    "BubbleNow",
    "Bubbles",
    "Speech",
]


class Bubbles:
    """The Bubbles of one session, each change told to `show` with its Target language. A Bubble holds one person's
    speech until they pause or it runs its longest, and is translated per Target language read, one finished clause
    at a time, a failed or late translation showing nothing. Every request of the translator and its answer is told to
    `recorder`."""

    def __init__(
        self,
        translator: Translator,
        clock: Clock,
        entries: TranslationSection,
        show: Callable[[str, BubbleNow | BubbleGone], None],
        recorder: Recorder,
        source_languages: frozenset[str],
    ) -> None:
        self._entries = entries
        self._show = show
        # Shared by every Target language.
        self._asking = Asking(translator, clock, entries.time_limit_seconds, recorder)
        self._identities = Identities(source_languages, entries.shared_script_sureness, recorder)
        # The Bubbles of each Target language read, or kept to be read again.
        self._in: dict[str, BubblesIn] = {}
        # Every Live line with words heard so far, by id, which a Target language newly read never shows.
        self._lines_heard: set[int] = set()

    def read_in(self, languages: frozenset[str], kept: frozenset[str]) -> None:
        """From now on Bubbles show in each of `languages` alone, one newly read showing only speech begun from now on.
        Each of `kept`, read before, is translated into no more, but once read again shows its earlier Bubbles too."""
        for language, bubbles in self._in.items():
            if language not in languages:
                bubbles.stop()
        # In one order every time, so the same session asks for the same translations in the same order.
        self._in = {
            language: self._in.get(language)
            or BubblesIn(language, self._entries, self._identities, self._asking, self._show)
            for language in sorted(languages | kept)
        }
        for language in languages:
            self._in[language].read(self._lines_heard)

    def speak(self, source_languages: frozenset[str]) -> None:
        """From now on the session's Source languages are `source_languages`. Only later speech follows them: every
        Bubble begun before keeps the language it was told, and shows as it did."""
        if source_languages == self._identities.source_languages:
            return
        for bubbles in self._in.values():
            bubbles.keep_languages()
        self._identities.source_languages = source_languages

    def heard(self, speech: Iterable[Speech], heard_to: float) -> None:
        """Each of `speech` changed, in the order said, and shows in its person's Bubble. The session has heard up to
        `heard_to`, in seconds on the session's clock, so each Bubble whose person has paused that long by then ends."""
        for changed in speech:
            if changed.words:
                self._lines_heard.add(changed.line)
            else:
                self._lines_heard.discard(changed.line)
                self._identities.taken_back(changed.line)
            for bubbles in self._in.values():
                bubbles.heard(changed)
        for bubbles in self._in.values():
            bubbles.heard_to(heard_to)

    def merged(self, was: int, voice: int) -> dict[str, list[int]]:
        """Every line and Bubble of Voice `was` is `voice`'s from now on, each Bubble rebuilt keeping every clause shown.
        Answers with each Bubble made one's id, by Target language."""
        return self._given(was, voice, None)

    def moved(self, was: int, voice: int, lines: frozenset[int]) -> dict[str, list[int]]:
        """The lines `lines` of Voice `was`, by Live line id, are `voice`'s from now on, as is each Bubble mostly of them,
        rebuilt keeping every clause shown. Answers with each Bubble made one's id, by Target language."""
        return self._given(was, voice, lines)

    def _given(self, was: int, voice: int, lines: frozenset[int] | None) -> dict[str, list[int]]:
        made_one = {language: bubbles.given(was, voice, lines) for language, bubbles in self._in.items()}
        return {language: ids for language, ids in made_one.items() if ids}

    def shown_in(self, language: str) -> tuple[BubbleNow, ...]:
        """Every Bubble in `language` as it shows now, in the order they began. `language` must already be read."""
        return self._in[language].now()

    def heard_everything(self) -> None:
        """No more speech will be heard: every Bubble takes no more, and each whose words are all saved has the rest of
        its words translated, as none of them can change any more."""
        for bubbles in self._in.values():
            bubbles.heard_to(math.inf)

    async def translated_everything(self) -> None:
        """Returns once every translation asked for so far, and every one asked for again as they answered, has
        answered or been given up, its Bubble shown."""
        await self._asking.all_answered()
