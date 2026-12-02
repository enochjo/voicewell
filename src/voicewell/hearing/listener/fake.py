"""The Listener's one fake, for tests (ADR 39)."""

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from voicewell.hearing.listener import RATE, Guess, Guesses, Heard, SpeakerTurn, Spent, Trip, Voiceprint, Window

# How long each word of the script lasts, in seconds, one after the other.
WORD_SECONDS = 0.5
# How long each moment lasts, in seconds; a power of two, so every time the fake gives is exact.
MOMENT_SECONDS = 1 / 64
# A word's letters are heard over all its moments but the last, which is heard as a word break.
LETTER_MOMENTS = round(WORD_SECONDS / MOMENT_SECONDS) - 1
# A word is heard only where every hundredth of a second of it holds sound at least this loud, as a share of full scale.
SOUND = 0.01
# How many seconds the fake's GPU works for each second of audio a trip owes the Diarizer: a made-up figure, so tests
# can work out a cost by hand.
GPU_SECONDS_PER_PHONE_SECOND = 0.05


@dataclass(frozen=True)
class Said:
    """One line of the fake's script: `speaker` says `words`, starting `at` seconds after the session's start, each word
    lasting half a second, one after the other. Each Phone in `heard_by`, by its name, hears it, at the loudness given,
    as a share of full scale; no other Phone hears it. A Phone's speech model's likeliest guesses spell the words as
    `words` does, unless `misheard_by` spells them otherwise for that Phone, letter for letter; then `words` spells its
    next guesses."""

    speaker: str
    at: float
    words: str
    heard_by: Mapping[str, float]
    misheard_by: Mapping[str, str] = field(default_factory=dict)


class FakeListener:
    """A Listener that hears only its script, whatever the audio holds, knowing the Phone a window is of by the name
    `named` gives it.

    A Grid run hears every scripted word its Phone hears that lies wholly inside its window, where every hundredth of a
    second of the window's audio over the word holds sound, at least 1% of full scale; where two such words overlap, it
    hears the one its Phone hears louder, or of two equally loud the one the script gives later. Its moments are 1/64 s
    long. A heard word's letters are guessed evenly over its moments but the last, which is guessed as a word break, and
    nothing is guessed elsewhere. At each moment its likeliest guess scores 0 and each next one 1 less. The Diarizer
    hears each scripted line its Phone hears as one turn of its speaker, wherever that turn meets the audio it is
    owed. A Phone's speakers are numbered from 0 in the order the script first gives them for that Phone. Each turn's
    voiceprint is its speaker's, whichever Phone heard them: one speaker's voiceprints have a likeness of 1, two
    speakers' of 0. It gives `builds` as its models' builds, so a test can stand in for any.

    The speech model hears only the windows transcribed, and guesses nothing for the rest.

    Each trip says its GPU worked GPU_SECONDS_PER_PHONE_SECOND, 0.05 s, for each second of audio the trip's windows owed the Diarizer, and spent
    nothing else.
    """

    def __init__(self, script: Sequence[Said], builds: tuple[str, ...], named: Callable[[int], str]) -> None:
        self._script = script
        self._named = named
        self.builds = builds
        # One voiceprint per speaker, pointing a way of its own, so two speakers' share nothing.
        everyone = list(dict.fromkeys(said.speaker for said in script))
        self._voiceprints = {
            speaker: Voiceprint(tuple(float(number == mine) for number in range(len(everyone))))
            for mine, speaker in enumerate(everyone)
        }

    async def hear(self, windows: Sequence[Window]) -> Trip:
        heard = [self._hear(window) for window in windows]
        gpu = GPU_SECONDS_PER_PHONE_SECOND * sum(window.diarizer_owed for window in windows) / RATE
        return Trip(
            heard, Spent(trip=0.0, preparing=0.0, gpu=gpu, reading_out=0.0, cores_offered=1, cpu_busy=0.0, gpu_busy=0.0)
        )

    def _hear(self, window: Window) -> Heard:
        ends_at = window.starts_at + len(window.samples) / RATE
        owed_from = ends_at - window.diarizer_owed / RATE
        phone = self._named(window.phone)
        lines = [said for said in self._script if phone in said.heard_by]
        speakers = list(dict.fromkeys(said.speaker for said in lines))
        # Each heard word's loudness, start, and spellings in the order the speech model guesses them.
        words: list[tuple[float, float, tuple[str, ...]]] = []
        turns: list[SpeakerTurn] = []
        for said in lines:
            misheard = said.misheard_by.get(phone)
            spellings = list(zip(*(spelt.split() for spelt in (misheard, said.words) if spelt), strict=True))
            for number, spelt in enumerate(spellings):
                start = said.at + number * WORD_SECONDS
                if window.starts_at <= start and start + WORD_SECONDS <= ends_at and self._sounds(window, start):
                    words.append((said.heard_by[phone], start, spelt))
            start, end = max(said.at, owed_from), min(said.at + len(spellings) * WORD_SECONDS, ends_at)
            if start < end:
                turns.append(SpeakerTurn(speakers.index(said.speaker), start, end, self._voiceprints[said.speaker]))
        moments: list[Guesses] = []
        for number in range(int((ends_at - window.starts_at) / MOMENT_SECONDS) if window.transcribed else 0):
            start = window.starts_at + number * MOMENT_SECONDS
            guesses: tuple[str, ...] = ("",)
            # Quietest first, so that where words overlap, the louder is guessed.
            for _, word_start, spelt in sorted(words, key=lambda word: word[0]):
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
