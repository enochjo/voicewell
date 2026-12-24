"""What every Target language's copy of a Bubble shares: its id and the one language it is in, each known by its lines."""

import itertools
from dataclasses import dataclass

from voicewell.session.bubbles.bubble import Bubble
from voicewell.session.bubbles.events import LanguageTold
from voicewell.session.bubbles.telling_language import LanguageTeller
from voicewell.session.watcher import Watcher


@dataclass(frozen=True)
class _Told:
    """A Bubble's language: a Source language as it was told, or None for one no Phone spoke. Told again as its words
    change, until `kept`."""

    language: str | None
    kept: bool


class Identities:
    """Every Bubble's id and language. A language is told from a Bubble's words by `teller`, among `source_languages`, and told
    again from its words until it is kept."""

    def __init__(self, teller: LanguageTeller, watcher: Watcher) -> None:
        self.source_languages: frozenset[str] = frozenset()
        self._teller = teller
        self._watcher = watcher
        self._unused_ids = itertools.count()
        # By line: the id of the Bubble beginning with it, and the language of the one it is in.
        self._ids: dict[int, int] = {}
        self._told: dict[int, _Told] = {}

    def id_of(self, line: int) -> int:
        """The id of the Bubble beginning with the line `line`."""
        if line not in self._ids:
            self._ids[line] = next(self._unused_ids)
        return self._ids[line]

    def taken_back(self, line: int) -> None:
        """Every word of `line` was taken back: any said in it again begin another Bubble."""
        self._ids.pop(line, None)

    def language_of(self, bubble: Bubble, last: str | None) -> str | None:
        """The language `bubble` is in now, None for one no Phone speaks; `last` is its voice's last Bubble's, which a
        tie goes to."""
        was = self._last_told(bubble)
        if was is not None and was.kept:
            told = was
        else:
            told = _Told(self._told_from(bubble.words, last), kept=False)
        self._tell(bubble, told, newly=was is None or was.language != told.language)
        return told.language

    def last_language_of(self, bubble: Bubble) -> str | None:
        """The language `bubble` was in when last asked, None too if it never was."""
        told = self._last_told(bubble)
        return None if told is None else told.language

    def keep_language(self, bubble: Bubble, last: str | None) -> None:
        """`bubble` keeps the language it is in now, as `language_of` tells it, whatever is said in it later."""
        was = self._last_told(bubble)
        kept = _Told(self.language_of(bubble, last), kept=True)
        self._tell(bubble, kept, newly=was is None or not was.kept)

    def switches(self, bubble: Bubble, words: tuple[str, ...]) -> bool:
        """Whether `words` are in another language than `bubble`'s, a tie going to the Bubble's."""
        language = self._told_from(bubble.words, None)
        return self._told_from(words, language) != language

    def _told_from(self, words: tuple[str, ...], last: str | None) -> str | None:
        return self._teller.language_of(" ".join(words), self.source_languages, last)

    def _last_told(self, bubble: Bubble) -> _Told | None:
        # Kept by any of its lines, else told by its first told one.
        told = [self._told[line] for line in bubble.lines if line in self._told]
        return next((each for each in told if each.kept), told[0] if told else None)

    def _tell(self, bubble: Bubble, told: _Told, *, newly: bool) -> None:
        for line in bubble.lines:
            self._told[line] = told
        if newly:
            # Every copy of it begins with this line.
            first = next(iter(bubble.lines))
            said_at = min(line.said_at for line in bubble.lines.values())
            self._watcher.saw(LanguageTold(first, bubble.words, said_at, bubble.ends_at, told.language, kept=told.kept))
