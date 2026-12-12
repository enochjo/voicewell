"""The Transcript's lines as it gives them: each Word and each Saved line, shared by the Transcript's word and line
handling."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from voicewell.hearing import DROWNED_WORD, DrownedWord


@dataclass(frozen=True)
class Word:
    """One word of a Saved line, with when it was said, from `start` to `end`, and when it became `final`, all on the
    session's clock, the audio's own, in seconds from the session's start; the name of the Phone it was taken
    from: the one surest of it; and what was `said`: its spelling, as heard, or a Drowned word, with its Guessed word
    once guessed."""

    said: "str | DrownedWord"
    start: float
    end: float
    final: float
    phone: str

    @property
    def text(self) -> str:
        """The word as written: its spelling, its Guessed word, or DROWNED_WORD."""
        if isinstance(self.said, str):
            return self.said
        return self.said.guess if self.said.guess is not None else DROWNED_WORD

    @property
    def kind(self) -> Literal["heard", "drowned", "guessed"]:
        """What it is: a word heard, a Drowned word, or a Drowned word's Guessed word."""
        if isinstance(self.said, str):
            return "heard"
        return "drowned" if self.said.guess is None else "guessed"


@dataclass(frozen=True)
class SavedLine:
    """One stretch of one person's speech: its words in the order said, which never change once saved but for a
    Drowned word replaced by its guess, and the
    Temporary voice credited with it, numbered from 1 in the order a word was first kept for each voice, and changed
    only when its voice is joined into another; and the Live line it
    replaces, `live_line`, whose final words are its words."""

    voice: int
    words: tuple[Word, ...]
    live_line: int


def words_of(words: Iterable[Word]) -> str:
    """`words`, a line's, as said."""
    return " ".join(word.text for word in words)
