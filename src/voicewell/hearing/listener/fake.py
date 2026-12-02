"""The Listener's one fake, for tests, and the Models' seam's one fake inside it (ADRs 150, 121): Listening over
scripted models, which hear a script, and the sound of that script at each Phone, so one script drives both what a
table's Phones hear and what the models say of it."""

import functools
import math
import zlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
import torch

from voicewell.hearing.listener import RATE, Guess, Heard, Spent, Trip, Voiceprint, Window
from voicewell.hearing.listener.listening import DiarizerStep, Listening, Streaming, Stretch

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
# How the real Diarizer steps through a Phone's audio in the low-latency mode ADR 121 pins, as its processor gives it
# at the GPU listener's pinned revision: 10 ms frames, 72 to a step, each step heard once about a third of a second
# past its last frame has arrived, so talking is known about a second behind the sound.
REAL_STREAMING = Streaming(frame_samples=160, frames_per_step=72, first_chunk=16_680, chunk=17_040, reach_back=256)
# The rate the sound of a script is made at, the rate Phones send at most often.
SOUND_RATE = 48_000
# How many numbers the scripted voiceprint model gives. Each voiceprint is made of three parts, each this share of it:
# one every voice shares, one of its person's own, and one of its stretch's own, so one person's voiceprints are about
# 0.15 + 0.45 = 0.6 alike, moderately, and two people's about 0.15 alike, faintly. Values chosen, not measured, to lie
# either side of the Transcript's line between voices, so that the tests meet it; a voice pooled from many turns is
# about 0.77 like its person's next turn and 0.19 like anyone else's.
VOICEPRINT_NUMBERS = 256
EVERYONE_SHARE = 0.15
PERSON_SHARE = 0.45
STRETCH_SHARE = 0.4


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

    @property
    def end(self) -> float:
        """Where the line ends, in seconds after the session's start."""
        return self.at + len(self.words.split()) * WORD_SECONDS


class FakeListener(Listening):
    """A Listener that hears only its script, whatever the audio holds, knowing the Phone a window is of by its name:
    Listening over scripted models, so every rule of the Listener's own holds as in the GPU listener.

    The scripted speech model's moments are 1/64 s long, spread evenly over the window. It hears every scripted word
    its Phone hears that lies wholly inside the window, where every hundredth of a second of the window's audio over
    the word holds sound, at least 1% of full scale; where two such words overlap, it hears the one its Phone hears
    louder, or of two equally loud the one the script gives later. A heard word's letters are guessed evenly over its
    moments but the last, which is guessed as a word break, and nothing is guessed elsewhere. At each moment its
    likeliest guess scores 0 and each next one 1 less.

    The scripted Diarizer steps through each Phone's audio as `streaming` says, by default as the real Diarizer does,
    REAL_STREAMING, so it says who talked about a second behind the sound and never in a Phone's last second or so. It
    says a speaker talks in each frame that starts within a line its Phone hears, of every such line. A Phone's speakers
    are numbered from 0 in the order the script first gives them for that Phone. The scripted voiceprint model gives a
    voiceprint of the speaker a stretch is of, whichever Phone heard them, and of that stretch: one speaker's
    voiceprints are about 0.6 alike, moderately, and two speakers' about 0.15, faintly, so whether turns are one
    person's depends on where the line between them is drawn. It gives `builds` as its models' builds, so a test can
    stand in for any.

    Each trip says its GPU worked GPU_SECONDS_PER_PHONE_SECOND, 0.05 s, for each second of audio the trip's windows
    owed the Diarizer, and spent nothing else. Given `fails_at_beat`, the models fail, raising ModelsFailed, in the trip
    that carries a window at that beat of the Hearing grid, counted from 1, as a GPU that fails mid-session does.
    """

    def __init__(
        self,
        script: Sequence[Said],
        builds: tuple[str, ...],
        streaming: Streaming = REAL_STREAMING,
        fails_at_beat: int | None = None,
    ) -> None:
        super().__init__(_ScriptedModels(script, builds, streaming, fails_at_beat))


class ModelsFailed(Exception):
    """The Listener's fake's models failed in a trip, as it was scripted to."""


def sound_at(script: Sequence[Said], phone: str, background: float = 0.0) -> Callable[[int, np.ndarray], np.ndarray]:
    """What the Phone named `phone` hears at each moment of the session, as a Simulated Phone's mic: the voice of
    whoever `script` has it hear talking, at the loudness the script gives, over a hiss of its own at `background`, as
    a share of full scale. Each person's voice is a hiss of their own, the same at every Phone that hears them, so the
    Clock match can find it in two Phones' audio."""

    def hears(first: int, at: np.ndarray) -> np.ndarray:
        times = torch.from_numpy(at)
        sound = background * _voice(f"the hiss of Phone {phone}", times)
        for said in script:
            if phone in said.heard_by:
                talking = (times >= said.at) & (times < said.end)
                sound += talking * said.heard_by[phone] * _voice(said.speaker, times)
        return (sound * 32767).round().short().numpy()

    return hears


@functools.cache
def _hiss(speaker: str, second: int) -> torch.Tensor:
    """`speaker`'s hiss over one second of the session, the `second`th, at SOUND_RATE."""
    generator = torch.Generator().manual_seed(zlib.crc32(f"{speaker} {second}".encode()))
    return torch.randn(SOUND_RATE, generator=generator, dtype=torch.float64)


def _voice(speaker: str, times: torch.Tensor) -> torch.Tensor:
    """What `speaker` sounds like at each of `times`, in session seconds, heard at full scale's loudness."""
    places = times * SOUND_RATE
    first = places.floor().long()
    from_second = int(first.min()) // SOUND_RATE
    seconds = range(from_second, int(first.max()) // SOUND_RATE + 2)
    sound = torch.cat([_hiss(speaker, second) for second in seconds])
    first -= from_second * SOUND_RATE
    between = places - places.floor()
    sounds: torch.Tensor = sound[first] * (1 - between) + sound[first + 1] * between
    return sounds


class _ScriptedModels:
    """The Models' seam's fake: the scripted models FakeListener describes."""

    def __init__(
        self,
        script: Sequence[Said],
        builds: tuple[str, ...],
        streaming: Streaming,
        fails_at_beat: int | None,
    ) -> None:
        self.streaming = streaming
        self._script = script
        self._fails_at_beat = fails_at_beat
        self.builds = builds
        # Every voiceprint points partly the way every voice shares, the first number's, and partly its speaker's own
        # way, one number of their own; the rest of the numbers are its stretch's own.
        self._people = list(dict.fromkeys(said.speaker for said in script))

    async def trip(self, windows: Sequence[Window], hear: Callable[[], list[Heard]]) -> Trip:
        if any(window.beat == self._fails_at_beat for window in windows):
            raise ModelsFailed(f"the scripted models fail at beat {self._fails_at_beat}")
        gpu = GPU_SECONDS_PER_PHONE_SECOND * sum(window.diarizer_owed for window in windows) / RATE
        return Trip(
            hear(),
            Spent(trip=0.0, preparing=0.0, gpu=gpu, reading_out=0.0, cores_offered=1, cpu_busy=0.0, gpu_busy=0.0),
        )

    def _lines(self, phone: str) -> list[Said]:
        """The lines the Phone named `phone` hears, in the script's order."""
        return [said for said in self._script if phone in said.heard_by]

    def _speakers(self, phone: str) -> list[str]:
        """Phone `phone`'s speakers, in the order its Diarizer numbers them."""
        return list(dict.fromkeys(said.speaker for said in self._lines(phone)))

    def diarize(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        chances = []
        frames_per_step, frame_samples = self.streaming.frames_per_step, self.streaming.frame_samples
        for step in steps:
            speakers = self._speakers(step.phone)
            frames = step.starts_at + torch.arange(frames_per_step, dtype=torch.float64) * frame_samples / RATE
            talking = torch.zeros(frames_per_step, len(speakers))
            for said in self._lines(step.phone):
                talks = (frames >= said.at) & (frames < said.end)
                column = speakers.index(said.speaker)
                talking[:, column] = torch.maximum(talking[:, column], talks.float())
            chances.append(talking)
        return chances

    def voiceprints(self, stretches: Sequence[Stretch]) -> list[Voiceprint]:
        return [self._voiceprint(stretch) for stretch in stretches]

    def _voiceprint(self, stretch: Stretch) -> Voiceprint:
        speaker = self._speakers(stretch.phone)[stretch.speaker]
        stretchs_own = 1 + len(self._people)
        seed = f"{stretch.phone} {speaker} {stretch.starts_at} {len(stretch.samples)}"
        heard = torch.randn(
            VOICEPRINT_NUMBERS - stretchs_own, generator=torch.Generator().manual_seed(zlib.crc32(seed.encode()))
        )
        values = torch.zeros(VOICEPRINT_NUMBERS)
        values[0] = math.sqrt(EVERYONE_SHARE)
        values[1 + self._people.index(speaker)] = math.sqrt(PERSON_SHARE)
        values[stretchs_own:] = math.sqrt(STRETCH_SHARE) * heard / heard.norm()
        return Voiceprint(tuple(values.tolist()))

    def transcribe(self, windows: Sequence[Window]) -> list[tuple[tuple[Guess, ...], ...]]:
        return [self._transcribe(window) for window in windows]

    def _transcribe(self, window: Window) -> tuple[tuple[Guess, ...], ...]:
        ends_at = window.starts_at + len(window.samples) / RATE
        # Each heard word's loudness, start, and spellings in the order the speech model guesses them.
        words: list[tuple[float, float, tuple[str, ...]]] = []
        for said in self._lines(window.phone):
            misheard = said.misheard_by.get(window.phone)
            spellings = list(zip(*(spelt.split() for spelt in (misheard, said.words) if spelt), strict=True))
            for number, spelt in enumerate(spellings):
                start = said.at + number * WORD_SECONDS
                if window.starts_at <= start and start + WORD_SECONDS <= ends_at and self._sounds(window, start):
                    words.append((said.heard_by[window.phone], start, spelt))
        moments: list[tuple[Guess, ...]] = []
        for number in range(int((ends_at - window.starts_at) / MOMENT_SECONDS)):
            start = window.starts_at + number * MOMENT_SECONDS
            guesses: tuple[str, ...] = ("",)
            # Quietest first, so that where words overlap, the louder is guessed.
            for _, word_start, spelt in sorted(words, key=lambda word: word[0]):
                if word_start <= start < word_start + WORD_SECONDS:
                    guesses = self._guesses(spelt, int((start - word_start) / MOMENT_SECONDS))
            moments.append(tuple(Guess(spelling, float(-rank)) for rank, spelling in enumerate(guesses)))
        return tuple(moments)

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
