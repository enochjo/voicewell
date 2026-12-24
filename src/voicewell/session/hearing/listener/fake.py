"""The Listener's one fake, for tests, and the Models' seam's one fake inside it: Listening over
scripted models, which hear a script, and the sound of that script at each Phone, so one script drives both what a
table's Phones hear and what the models say of it."""

import functools
import math
import zlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import torch

from voicewell.session.hearing.build import DIARIZER_FRAME_SAMPLES, RATE
from voicewell.session.hearing.listener import Guess, Heard, Spent, Trip, Voiceprint, Window
from voicewell.session.hearing.listener.listening import DiarizerStep, Listening, Streaming, Stretch

# How long each word of the script lasts, in seconds, one after the other.
WORD_SECONDS = 0.5
# How long each moment lasts, in seconds; a power of two, so every time the fake gives is exact.
MOMENT_SECONDS = 1 / 64
# A word's letters are heard over all its moments but the last, which is heard as a word break.
LETTER_MOMENTS = round(WORD_SECONDS / MOMENT_SECONDS) - 1
# A word is heard only where every hundredth of a second of it holds sound at least this loud, as a share of full scale.
SOUND = 0.01
# How many seconds the fake's GPU works listening to each second of audio a trip owes the Diarizer, and transcribing
# each such second of a window it transcribes: made-up figures.
LISTENING_GPU_SECONDS_PER_PHONE_SECOND = 0.04
TRANSCRIBING_GPU_SECONDS_PER_PHONE_SECOND = 0.05
# The chance the scripted Diarizer gives each speaker at a frame where two or more talk at once: above even, short of
# sure, as the real Diarizer is less sure of two people at once. Chosen, not measured.
TALKING_AT_ONCE = 0.6
# How the real Diarizer steps through a Phone's audio, as the processor of its pinned build says, so that talking is known
# about a second behind the sound.
REAL_STREAMING = Streaming(DIARIZER_FRAME_SAMPLES, frames_per_step=72, first_chunk=16_680, chunk=17_040, reach_back=256)
# The rate the sound of a script is made at, the rate Phones send at most often.
SOUND_RATE = 48_000
# How many numbers the scripted voiceprint model gives to each way a voice sounds. Chosen.
WAY_NUMBERS = 400
# Each voiceprint's shares of every voice's way, its person's and its stretch's own: one person's about 0.6 alike, two people's
# about 0.15, so the Voice decision tells them. Chosen.
EVERYONE_SHARE = 0.15
PERSON_SHARE = 0.45
STRETCH_SHARE = 0.4
# A voice_unsure line's shares, as a short turn's or a noisy room's: one person's unsure turns about 0.7 alike and 0.57
# like their others, less alike than their sure turns. Chosen, not measured.
VOICE_UNSURE_PERSON_SHARE = 0.4
VOICE_UNSURE_SHARE = 0.15
VOICE_UNSURE_STRETCH_SHARE = 0.3


@dataclass(frozen=True)
class Said:
    """One line of the fake's script: `speaker` says `words` from `at` session seconds, half a second a word, heard by the Phones in
    `heard_by` at the loudness given, or by every Phone at one. `voice_unsure` voiceprints sound unsure; `murmured_over` is the
    chance the Diarizer gives each other speaker of talking too; unless `marked`, it gives nobody any."""

    speaker: str
    at: float
    words: str
    heard_by: Mapping[str, float] | float
    voice_unsure: bool = False
    murmured_over: float = 0.0
    marked: bool = True

    @property
    def end(self) -> float:
        """Where the line ends, in seconds after the session's start."""
        return self.at + len(self.words.split()) * WORD_SECONDS

    def loudness(self, phone: str) -> float:
        """How loud the Phone named `phone` hears it, 0 when it doesn't."""
        return self.heard_by.get(phone, 0) if isinstance(self.heard_by, Mapping) else self.heard_by


class FakeListener(Listening):
    """A Listener that hears only its script, in any audio loud enough over a word, with the Listener's own rules as in the GPU
    listener. A line added to the script before its sound arrives is heard too. A Phone's speakers are numbered as the script
    first gives them; it reports `builds`. In the trip carrying the beat `fails_at_beat`, counted from 1, its models raise
    ModelsFailed, as a GPU failing mid-session does."""

    def __init__(
        self,
        script: Sequence[Said],
        builds: tuple[str, ...],
        fails_at_beat: int | None = None,
    ) -> None:
        super().__init__(_ScriptedModels(script, builds, fails_at_beat))


class ModelsFailed(Exception):
    """The Listener's fake's models failed in a trip, as it was scripted to."""


def sound_at(script: Sequence[Said], phone: str, background: float = 0.0) -> Callable[[int, np.ndarray], np.ndarray]:
    """What the Phone named `phone` hears at each moment, as a Simulated Phone's mic: each voice `script` has it hear,
    over its own hiss at `background`. A voice sounds the same at every Phone, so the Clock match can find it."""

    def hears(first: int, at: np.ndarray) -> np.ndarray:
        times = torch.from_numpy(at)
        sound = background * _voice(f"the hiss of Phone {phone}", times)
        for said in script:
            if loudness := said.loudness(phone):
                talking = (times >= said.at) & (times < said.end)
                sound += talking * loudness * _voice(said.speaker, times)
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


def _way(of: str, share: float) -> torch.Tensor:
    """The way a voice sounds known by `of`, such as a person's name, alike in every script and session, as `share` of a
    voiceprint."""
    way = torch.randn(WAY_NUMBERS, generator=torch.Generator().manual_seed(zlib.crc32(of.encode())))
    shared: torch.Tensor = math.sqrt(share) * way / way.norm()
    return shared


class _ScriptedModels:
    """The Models' seam's fake: models that hear only a script."""

    def __init__(
        self,
        script: Sequence[Said],
        builds: tuple[str, ...],
        fails_at_beat: int | None,
    ) -> None:
        self.streaming = REAL_STREAMING
        self._script = script
        self._fails_at_beat = fails_at_beat
        self.builds = builds

    async def trip(self, windows: Sequence[Window], hear: Callable[[], list[Heard]]) -> Trip:
        if any(window.beat == self._fails_at_beat for window in windows):
            raise ModelsFailed(f"the scripted models fail at beat {self._fails_at_beat}")
        owed = sum(window.diarizer_owed for window in windows) / RATE
        transcribing = TRANSCRIBING_GPU_SECONDS_PER_PHONE_SECOND * owed
        gpu = LISTENING_GPU_SECONDS_PER_PHONE_SECOND * owed + transcribing
        spent = Spent(
            trip=0.0,
            preparing=0.0,
            gpu=gpu,
            transcribing=transcribing,
            reading_out=0.0,
            cores_offered=1,
            cpu_busy=0.0,
            gpu_busy=0.0,
        )
        return Trip(hear(), spent)

    def _lines(self, phone: str) -> list[Said]:
        """The lines the Phone named `phone` hears, in the script's order."""
        return [said for said in self._script if said.loudness(phone)]

    def _marked(self, phone: str) -> list[Said]:
        """The lines the Phone named `phone` hears that its Diarizer marks, in the script's order."""
        return [said for said in self._lines(phone) if said.marked]

    def _speakers(self, phone: str) -> list[str]:
        """Phone `phone`'s speakers, in the order its Diarizer numbers them."""
        return list(dict.fromkeys(said.speaker for said in self._marked(phone)))

    def diarize(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        chances = []
        frames_per_step, frame_samples = self.streaming.frames_per_step, self.streaming.frame_samples
        for step in steps:
            speakers = self._speakers(step.phone)
            frames = step.starts_at + torch.arange(frames_per_step, dtype=torch.float64) * frame_samples / RATE
            talking = torch.zeros(frames_per_step, len(speakers))
            murmured = torch.zeros(frames_per_step, len(speakers))
            for said in self._marked(step.phone):
                talks = ((frames >= said.at) & (frames < said.end)).float()
                column = speakers.index(said.speaker)
                talking[:, column] = torch.maximum(talking[:, column], talks)
                others = torch.arange(len(speakers)) != column
                murmured[:, others] = torch.maximum(murmured[:, others], said.murmured_over * talks[:, None])
            at_once = talking.sum(dim=1, keepdim=True) > 1
            chances.append(torch.maximum(torch.where(at_once, talking * TALKING_AT_ONCE, talking), murmured))
        return chances

    def voiceprints(self, stretches: Sequence[Stretch]) -> list[Voiceprint]:
        return [self._voiceprint(stretch) for stretch in stretches]

    def _voiceprint(self, stretch: Stretch) -> Voiceprint:
        speaker = self._speakers(stretch.phone)[stretch.speaker]
        own = f"{stretch.phone} {speaker} {stretch.starts_at} {len(stretch.samples)}"
        if self._unsure(stretch, speaker):
            person, unsure, stretchs = VOICE_UNSURE_PERSON_SHARE, VOICE_UNSURE_SHARE, VOICE_UNSURE_STRETCH_SHARE
        else:
            person, unsure, stretchs = PERSON_SHARE, 0.0, STRETCH_SHARE
        ways = (_way(speaker, person), _way(speaker, unsure), _way(own, stretchs))
        return Voiceprint((math.sqrt(EVERYONE_SHARE), *torch.cat(ways).tolist()))

    def _unsure(self, stretch: Stretch, speaker: str) -> bool:
        """Whether `stretch`, of `speaker`, lies mostly within a voice_unsure line of theirs its Phone hears."""
        ends_at = stretch.starts_at + len(stretch.samples) / RATE
        within = sum(
            max(0.0, min(ends_at, said.end) - max(stretch.starts_at, said.at))
            for said in self._marked(stretch.phone)
            if said.speaker == speaker and said.voice_unsure
        )
        return within > (ends_at - stretch.starts_at) / 2

    def transcribe(self, windows: Sequence[Window]) -> list[tuple[tuple[Guess, ...], ...]]:
        return [self._transcribe(window) for window in windows]

    def _transcribe(self, window: Window) -> tuple[tuple[Guess, ...], ...]:
        ends_at = window.starts_at + len(window.samples) / RATE
        # Each heard word's loudness, start and spelling.
        words: list[tuple[float, float, str]] = []
        for said in self._lines(window.phone):
            for number, word in enumerate(said.words.split()):
                start = said.at + number * WORD_SECONDS
                if window.starts_at <= start and start + WORD_SECONDS <= ends_at and self._sounds(window, start):
                    words.append((said.loudness(window.phone), start, word))
        moments: list[tuple[Guess, ...]] = []
        for number in range(int((ends_at - window.starts_at) / MOMENT_SECONDS)):
            start = window.starts_at + number * MOMENT_SECONDS
            guesses: tuple[Guess, ...] = (Guess("", 0.0),)
            # Quietest first, so that where words overlap, the louder is guessed.
            for _, word_start, word in sorted(words, key=lambda word: word[0]):
                if word_start <= start < word_start + WORD_SECONDS:
                    guesses = self._guesses(word, int((start - word_start) / MOMENT_SECONDS))
            moments.append(guesses)
        return tuple(moments)

    @staticmethod
    def _guesses(word: str, moment: int) -> tuple[Guess, ...]:
        """The guesses, likeliest first, at the `moment`th moment of `word`."""
        if moment == LETTER_MOMENTS:
            return (Guess(" ", 0.0), Guess("", -10.0))
        letters = len(word)
        letter = moment * letters // LETTER_MOMENTS
        # A letter that repeats the one before begins with nothing guessed, so both are written.
        begins = moment == math.ceil(letter * LETTER_MOMENTS / letters)
        if begins and letter and word[letter] == word[letter - 1]:
            return (Guess("", 0.0),)
        return (Guess(word[letter], 0.0), Guess("", -10.0))

    @staticmethod
    def _sounds(window: Window, start: float) -> bool:
        first = round((start - window.starts_at) * RATE)
        word = window.samples[first : first + round(WORD_SECONDS * RATE)]
        hundredths = word.reshape(-1, RATE // 100)
        return bool((hundredths.square().mean(dim=1).sqrt() >= SOUND).all())
