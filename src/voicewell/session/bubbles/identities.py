import itertools
from dataclasses import dataclass

from voicewell.session.bubbles.bubble import Bubble
from voicewell.session.bubbles.events import LanguageTold
from voicewell.session.bubbles.telling_language import LanguageTeller
from voicewell.session.watcher import Watcher


@dataclass(frozen=True)
class _Told:
    language: str | None
    kept: bool


class Identities:
    def __init__(self, teller: LanguageTeller, watcher: Watcher[LanguageTold]) -> None:
        self.source_languages: frozenset[str] = frozenset()
        self._teller = teller
        self._watcher = watcher
        self._unused_ids = itertools.count()
        self._ids: dict[int, int] = {}
        self._told: dict[int, _Told] = {}

    def id_of(self, line: int) -> int:
        if line not in self._ids:
            self._ids[line] = next(self._unused_ids)
        return self._ids[line]

    def taken_back(self, line: int) -> None:
        self._ids.pop(line, None)

    def language_of(self, bubble: Bubble, last: str | None) -> str | None:
        was = self._last_told(bubble)
        if was is not None and was.kept:
            told = was
        else:
            told = _Told(self._told_from(bubble.words, last), kept=False)
        self._tell(bubble, told, newly=was is None or was.language != told.language)
        return told.language

    def last_language_of(self, bubble: Bubble) -> str | None:
        told = self._last_told(bubble)
        return None if told is None else told.language

    def keep_language(self, bubble: Bubble, last: str | None) -> None:
        was = self._last_told(bubble)
        kept = _Told(self.language_of(bubble, last), kept=True)
        self._tell(bubble, kept, newly=was is None or not was.kept)

    def switches(self, bubble: Bubble, words: tuple[str, ...]) -> bool:
        language = self._told_from(bubble.words, None)
        return self._told_from(words, language) != language

    def _told_from(self, words: tuple[str, ...], last: str | None) -> str | None:
        return self._teller.language_of(" ".join(words), self.source_languages, last)

    def _last_told(self, bubble: Bubble) -> _Told | None:
        told = [self._told[line] for line in bubble.lines if line in self._told]
        return next((each for each in told if each.kept), told[0] if told else None)

    def _tell(self, bubble: Bubble, told: _Told, *, newly: bool) -> None:
        for line in bubble.lines:
            self._told[line] = told
        if newly:
            first = next(iter(bubble.lines))
            said_at = min(line.said_at for line in bubble.lines.values())
            self._watcher.saw(LanguageTold(first, bubble.words, said_at, bubble.ends_at, told.language, kept=told.kept))
