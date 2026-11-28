"""The Transcript: all of a session's Saved lines in order, each credited to a Temporary voice, made from what Hearing
heard at each beat. Each word is taken from the Grid run that heard it in the middle of its window (ADR 13)."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from voicewell.hearing import HeardBeat, SpeakerTurn

__all__ = ["SavedLine", "Transcript", "Word"]

# A Saved line is cut where its speech pauses this long, in seconds. An untuned starting value
# (docs/research/picking-settings.md: a line closes 0.7 s into a pause).
PAUSE_SECONDS = 0.7
# The longest line length: a Saved line is cut before a word that would take it past this many seconds from its first
# word's start. An unmeasured starting value.
LONGEST_LINE_SECONDS = 20.0


@dataclass(frozen=True)
class Word:
    """One word of a Saved line, with when it was said, from `start` to `end`, and when it became `final`, all on the
    session's clock, the audio's own, in seconds from the session's start (ADR 66)."""

    text: str
    start: float
    end: float
    final: float


@dataclass(frozen=True)
class SavedLine:
    """One stretch of one person's speech, cut from one Recording: its words in the order said, which never change
    once saved, and the Temporary voice credited with it, numbered from 1 in the order voices were first credited."""

    voice: int
    words: tuple[Word, ...]


class Transcript:
    """The Saved lines made so far from the beats Hearing hands it, in order.

    A word becomes final at the beat whose Grid run heard its start in the middle stretch of its window, and only
    final words are saved. A Saved line is cut at a pause or before its longest line length. It is saved once a
    pause after it is certain, and credited to the Temporary voice of the Diarizer's speaker heard most over its words.
    Each speaker of each Phone has a Temporary voice of its own.
    """

    def __init__(self, spoken_languages: frozenset[str]) -> None:
        # The Spoken languages, each its ISO 639-3 code such as "eng", to which transcription is held (ADR 12; #68).
        self._spoken_languages = spoken_languages
        self._saved: list[SavedLine] = []
        self._open: dict[int, _OpenLine] = {}
        self._voices: dict[tuple[int, int | None], int] = {}

    def take(self, beat: HeardBeat) -> None:
        """Adds what was heard at `beat`, the next beat of the Hearing grid."""
        for heard in beat.heard:
            line = self._open.setdefault(heard.phone, _OpenLine())
            line.turns.extend(heard.turns)
            owned = [word for word in heard.words if beat.middle_from <= word.start < beat.middle_to]
            for word in sorted(owned, key=lambda word: word.start):
                if line.words and (
                    word.start - line.words[-1].end >= PAUSE_SECONDS
                    or word.end - line.words[0].start > LONGEST_LINE_SECONDS
                ):
                    self._save(heard.phone, line)
                line.words.append(Word(word.text, word.start, word.end, beat.at))
            if line.words and beat.middle_to - line.words[-1].end >= PAUSE_SECONDS:
                self._save(heard.phone, line)

    def so_far(self) -> tuple[SavedLine, ...]:
        """Every Saved line so far, in the order said."""
        return tuple(sorted(self._saved, key=lambda line: line.words[0].start))

    def _save(self, phone: int, line: "_OpenLine") -> None:
        speaker = _speaker_heard_most(line.turns, line.words)
        voice = self._voices.setdefault((phone, speaker), len(self._voices) + 1)
        self._saved.append(SavedLine(voice, tuple(line.words)))
        # Turns that ended within the saved line can't overlap a later word.
        line.turns[:] = [turn for turn in line.turns if turn.end > line.words[-1].end]
        line.words.clear()


@dataclass
class _OpenLine:
    words: list[Word] = field(default_factory=list)
    turns: list[SpeakerTurn] = field(default_factory=list)


def _speaker_heard_most(turns: Iterable[SpeakerTurn], words: Iterable[Word]) -> int | None:
    """The speaker whose turns overlap the words longest, or None when the Diarizer heard nobody over them."""
    overlaps: dict[int, float] = {}
    for word in words:
        for turn in turns:
            overlap = min(word.end, turn.end) - max(word.start, turn.start)
            if overlap > 0:
                overlaps[turn.speaker] = overlaps.get(turn.speaker, 0.0) + overlap
    return max(overlaps, key=lambda speaker: overlaps[speaker]) if overlaps else None
