"""The Transcript: all of a session's Saved lines in order, each credited to a Temporary voice, made from what Hearing
heard at each beat. Each word is taken from the Grid run that heard it in the middle of its window (ADR 13), and is
written only in the scripts of the Spoken languages (ADR 12)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

import regex

from voicewell.hearing import Guesses, HeardBeat, MissingAudio, SpeakerTurn

__all__ = ["SavedLine", "Transcript", "Word"]

# The ISO 15924 codes that name a mix of scripts, such as Japanese's, each with the Unicode scripts it mixes.
UNICODE_SCRIPTS_OF_MIXES = {
    "Jpan": ("Hani", "Hira", "Kana"),
    "Kore": ("Hang", "Hani"),
    "Hans": ("Hani",),
    "Hant": ("Hani",),
    "Hrkt": ("Hira", "Kana"),
}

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
    """The Saved lines made so far from the beats Hearing hands it, in order, held to `spoken_languages`.

    The Spoken languages are each written as its ISO 639-3 code and its script's ISO 15924 code, such as "eng_Latn"
    or "kor_Hang". From the speech model's guesses over each stretch of a Grid run's window, the likeliest is taken
    whose every letter is in one of their scripts or is one every script shares, such as a digit or punctuation; a
    stretch with no such guess is heard as nothing (ADR 12). A word becomes final at the beat whose Grid run heard its
    start in the middle stretch of its window, and only final words are saved. A Saved line is cut at a pause, at
    Missing audio or before its longest line length. It is saved once a pause after it is certain, or at once when
    Missing audio cuts it, and credited to the Temporary voice of the Diarizer's speaker heard most over its words.
    Each speaker of each Phone has a Temporary voice of its own.
    """

    def __init__(self, spoken_languages: frozenset[str]) -> None:
        # Unicode's Common and Inherited scripts hold what every script shares: the word break, digits, punctuation
        # and accents.
        scripts = ["Zyyy", "Zinh"]
        for language in spoken_languages:
            script = language.rpartition("_")[2]
            scripts.extend(UNICODE_SCRIPTS_OF_MIXES.get(script, (script,)))
        self._written_in_spoken_scripts = regex.compile(
            "[" + "".join(rf"\p{{sc={script}}}" for script in scripts) + "]*"
        )
        self._saved: list[SavedLine] = []
        self._open: dict[int, _OpenLine] = {}
        self._voices: dict[tuple[int, int | None], int] = {}

    def take(self, beat: HeardBeat) -> None:
        """Adds what was heard at `beat`, the next beat of the Hearing grid."""
        for heard in beat.heard:
            line = self._open.setdefault(heard.phone, _OpenLine())
            line.turns.extend(heard.turns)
            owned = [
                word
                for word in self._words(heard.guesses, final=beat.at)
                if beat.middle_from <= word.start < beat.middle_to
            ]
            heard_in_order: list[Word | MissingAudio] = [
                *owned,
                *(gap for gap in beat.missing if gap.phone == heard.phone),
            ]
            for word_or_gap in sorted(heard_in_order, key=lambda word_or_gap: word_or_gap.start):
                match word_or_gap:
                    case MissingAudio():
                        if line.words:
                            self._save(heard.phone, line)
                    case Word():
                        if line.words and (
                            word_or_gap.start - line.words[-1].end >= PAUSE_SECONDS
                            or word_or_gap.end - line.words[0].start > LONGEST_LINE_SECONDS
                        ):
                            self._save(heard.phone, line)
                        line.words.append(word_or_gap)
            if line.words and beat.middle_to - line.words[-1].end >= PAUSE_SECONDS:
                self._save(heard.phone, line)

    def so_far(self) -> tuple[SavedLine, ...]:
        """Every Saved line so far, in the order said."""
        return tuple(sorted(self._saved, key=lambda line: line.words[0].start))

    def _words(self, window: Sequence[Guesses], final: float) -> list[Word]:
        """The words written from the guesses over `window`'s stretches, in order, each becoming `final` then."""
        words: list[Word] = []
        text, start, end, picked_before = "", 0.0, 0.0, ""
        for stretch in window:
            picked = next(
                (guess for guess in stretch.likeliest if self._written_in_spoken_scripts.fullmatch(guess)), ""
            )
            if picked == " " and text:
                words.append(Word(text, start, end, final))
                text = ""
            elif picked not in ("", " "):
                if not text:
                    start = stretch.start
                if picked != picked_before:
                    text += picked
                end = stretch.end
            picked_before = picked
        if text:
            words.append(Word(text, start, end, final))
        return words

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
