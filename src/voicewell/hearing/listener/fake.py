"""The Listener's one fake, for tests (ADR 39)."""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from voicewell.hearing.listener import RATE, Guess, Guesses, Heard, SpeakerTurn, Trip, Window

# How long each word of the script lasts, in seconds, one after the other.
WORD_SECONDS = 0.5
# How long each moment lasts, in seconds; a power of two, so every time the fake gives is exact.
MOMENT_SECONDS = 1 / 64
# A word's letters are heard over all its moments but the last, which is heard as a word break.
LETTER_MOMENTS = round(WORD_SECONDS / MOMENT_SECONDS) - 1
# A word is heard only where every hundredth of a second of it holds sound at least this loud, as a share of full scale.
SOUND = 0.01


@dataclass(frozen=True)
class Said:
    """One line of the fake's script: Phone `phone` hears `speaker` say `words`, starting `at` seconds after the
    session's start, each word lasting half a second, one after the other. The speech model's likeliest guesses spell
    the words as `words` does, unless `first_guess` spells them otherwise, letter for letter; then `words` spells its
    next guesses."""

    phone: int
    speaker: str
    at: float
    words: str
    first_guess: str | None = None


class FakeListener:
    """A Listener that hears only its script, whatever the audio holds.

    A Grid run hears every scripted word of its Phone that lies wholly inside its window, where every hundredth of a
    second of the window's audio over the word holds sound, at least 1% of full scale. Its moments are 1/64 s long. A
    heard word's letters are guessed evenly over its moments but the last, which is guessed as a word break, and nothing
    is guessed elsewhere. At each moment its likeliest guess scores 0 and each next one 1 less. The Diarizer hears each
    scripted line of its Phone as one turn of its speaker, wherever that turn meets the audio it is owed. A Phone's
    speakers are numbered from 0 in the order the script first gives them for that Phone. It gives `builds` as its
    models' builds, so a test can stand in for any.
    """

    def __init__(self, script: Sequence[Said], builds: tuple[str, ...]) -> None:
        self._script = script
        self.builds = builds

    async def hear(self, windows: Sequence[Window]) -> Trip:
        return Trip([self._hear(window) for window in windows], None)

    def _hear(self, window: Window) -> Heard:
        ends_at = window.starts_at + len(window.samples) / RATE
        owed_from = ends_at - window.diarizer_owed / RATE
        lines = [said for said in self._script if said.phone == window.phone]
        speakers = list(dict.fromkeys(said.speaker for said in lines))
        # Each heard word's start, and its spellings in the order the speech model guesses them.
        words: list[tuple[float, tuple[str, ...]]] = []
        turns: list[SpeakerTurn] = []
        for said in lines:
            spellings = list(zip(*(spelt.split() for spelt in (said.first_guess, said.words) if spelt), strict=True))
            for number, spelt in enumerate(spellings):
                start = said.at + number * WORD_SECONDS
                if window.starts_at <= start and start + WORD_SECONDS <= ends_at and self._sounds(window, start):
                    words.append((start, spelt))
            start, end = max(said.at, owed_from), min(said.at + len(spellings) * WORD_SECONDS, ends_at)
            if start < end:
                turns.append(SpeakerTurn(speakers.index(said.speaker), start, end))
        moments: list[Guesses] = []
        for number in range(int((ends_at - window.starts_at) / MOMENT_SECONDS)):
            start = window.starts_at + number * MOMENT_SECONDS
            guesses: tuple[str, ...] = ("",)
            for word_start, spelt in words:
                if word_start <= start < word_start + WORD_SECONDS:
                    guesses = self._guesses(spelt, int((start - word_start) / MOMENT_SECONDS))
            scored = tuple(Guess(spelling, float(-rank)) for rank, spelling in enumerate(guesses))
            moments.append(Guesses(start, start + MOMENT_SECONDS, scored))
        return Heard(window.phone, tuple(moments), tuple(turns))

    @staticmethod
    def _guesses(spellings: tuple[str, ...], moment: int) -> tuple[str, ...]:
        """The guesses, likeliest first, at the `moment`th moment of a word the speech model spells as `spellings`."""
        if moment == LETTER_MOMENTS:
            return (" ", "")
        letters = len(spellings[0])
        letter = moment * letters // LETTER_MOMENTS
        # The letter's first moment, letter * LETTER_MOMENTS / letters rounded up; there nothing is guessed if the
        # letter repeats the one before, so both are written.
        first = math.ceil(letter * LETTER_MOMENTS / letters)
        guesses = [
            "" if moment == first and letter and spelt[letter] == spelt[letter - 1] else spelt[letter]
            for spelt in spellings
        ]
        return tuple(dict.fromkeys([*guesses, ""]))

    @staticmethod
    def _sounds(window: Window, start: float) -> bool:
        first = round((start - window.starts_at) * RATE)
        word = window.samples[first : first + round(WORD_SECONDS * RATE)]
        hundredths = word.reshape(-1, RATE // 100)
        return bool((hundredths.square().mean(dim=1).sqrt() >= SOUND).all())
