"""The Transcript's lines as it gives them: each Word and each Saved line, shared by the Transcript's word and line
handling."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Word:
    """One word of a Saved line, its `text` as heard, with when it was said, from `start` to `end`, and when it became
    `final`, all on the session's clock, the audio's own, in seconds from the session's start; and the name of the Phone
    it was taken from: the one surest of it."""

    text: str
    start: float
    end: float
    final: float
    phone: str


@dataclass(frozen=True)
class SavedLine:
    """One stretch of one person's speech: its words in the order said, which never change once saved; its Voice,
    numbered from 1 in the order voices first had a word kept, changed only when its voice is merged into another; and
    `live_line`, the Live line it replaces, whose final words are its words."""

    voice: int
    words: tuple[Word, ...]
    live_line: int


def words_of(words: Iterable[Word]) -> str:
    """`words`, a line's, as said."""
    return " ".join(word.text for word in words)
