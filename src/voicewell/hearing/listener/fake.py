"""The Listener's one fake, for tests, and the Models' seam's one fake inside it: Listening over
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
# How many seconds the fake's GPU works listening to each second of audio a trip owes the Diarizer, and transcribing
# each such second of a window it transcribes: made-up figures.
LISTENING_GPU_SECONDS_PER_PHONE_SECOND = 0.04
TRANSCRIBING_GPU_SECONDS_PER_PHONE_SECOND = 0.05
# How much less likely, as a log score, the speech model finds the right letter than the misheard one at each moment of
# a line it is unsure of: little enough that a likelier word in the word list wins.
UNSURE = 0.5
# How much less likely, as a log score, the speech model finds every guess over a word its Phone mishears, so that a
# Phone that hears the word right is the more confident on it.
MISHEARD = 1.0
# How much less likely, as a log score, the speech model finds every guess over a word of a mumbled line: barely sure of
# any, so today's word scorer shows "…" there.
MUMBLED = 4.0
# The chance the scripted Diarizer gives each speaker at a frame where two or more talk at once: above even, short of
# sure, as the real Diarizer is less sure of two people at once. Chosen, not measured.
TALKING_AT_ONCE = 0.6
# How the real Diarizer steps through a Phone's audio in the GPU listener's pinned low-latency mode, as its processor
# gives it: 10 ms frames, 72 to a step, so talking is known about a second behind the sound.
REAL_STREAMING = Streaming(frame_samples=160, frames_per_step=72, first_chunk=16_680, chunk=17_040, reach_back=256)
# The rate the sound of a script is made at, the rate Phones send at most often.
SOUND_RATE = 48_000
# How many numbers the scripted voiceprint model gives, and each voiceprint's shares of every voice's, its person's and
# its stretch's own: one person's about 0.6 alike, two people's 0.15, so the speaker scorer tells them. Chosen.
VOICEPRINT_NUMBERS = 264
EVERYONE_SHARE = 0.15
PERSON_SHARE = 0.45
STRETCH_SHARE = 0.4
# A voice_unsure line's shares, as a short turn or noisy room's: one person's unsure turns about 0.7 alike and 0.57
# like their others, either side of the join dial for turn and for whole voice. Chosen, not measured.
VOICE_UNSURE_PERSON_SHARE = 0.4
VOICE_UNSURE_SHARE = 0.15
VOICE_UNSURE_STRETCH_SHARE = 0.3
# How many numbers a person's own way may be, and as many how they sound when unsure: each person's one number is
# chosen by their name, so two names may share one and sound alike; a script that has two such people fails at once.
PERSONS_NUMBERS = 80
STRETCHS_OWN = 1 + 2 * PERSONS_NUMBERS
# The last numbers are rooms': a Phone's mic and spot colour every voice it hears. A script whose two Phones with rooms
# would share one fails at once.
ROOMS_NUMBERS = 8
ROOMS = VOICEPRINT_NUMBERS - ROOMS_NUMBERS


@dataclass(frozen=True)
class Said:
    """One line of the fake's script: `speaker` says `words` from `at` session seconds, half a second a word, heard only
    by the Phones in `heard_by` at the loudness given. `misheard_by` is a Phone's likelier spelling, far likelier unless
    `unsure`; a `voice_unsure` line's voiceprints sound unsure; `murmured_over` is the chance the Diarizer gives each
    other speaker of its Phone of talking too; a `mumbled` line's words the speech model is barely sure of."""

    speaker: str
    at: float
    words: str
    heard_by: Mapping[str, float]
    misheard_by: Mapping[str, str] = field(default_factory=dict)
    unsure: bool = False
    voice_unsure: bool = False
    murmured_over: float = 0.0
    mumbled: bool = False

    @property
    def end(self) -> float:
        """Where the line ends, in seconds after the session's start."""
        return self.at + len(self.words.split()) * WORD_SECONDS


class FakeListener(Listening):
    """A Listener that hears only its script, in any audio loud enough over a word, with the Listener's own rules as in
    the GPU listener. A Phone's speakers are numbered in the order the script first gives them; a Phone in `rooms`
    colours every voiceprint it hears by that share; it reports `builds`. Given `fails_at_beat`, counted from 1, its
    models raise ModelsFailed in the trip carrying that beat, as a GPU failing mid-session does."""

    def __init__(
        self,
        script: Sequence[Said],
        builds: tuple[str, ...],
        fails_at_beat: int | None = None,
        rooms: Mapping[str, float] | None = None,
    ) -> None:
        super().__init__(_ScriptedModels(script, builds, fails_at_beat, rooms or {}))


class ModelsFailed(Exception):
    """The Listener's fake's models failed in a trip, as it was scripted to."""


def sound_at(script: Sequence[Said], phone: str, background: float = 0.0) -> Callable[[int, np.ndarray], np.ndarray]:
    """What the Phone named `phone` hears at each moment, as a Simulated Phone's mic: each voice `script` has it hear,
    over its own hiss at `background`. A voice sounds the same at every Phone, so the Clock match can find it."""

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
    """The Models' seam's fake: models that hear only a script."""

    def __init__(
        self,
        script: Sequence[Said],
        builds: tuple[str, ...],
        fails_at_beat: int | None,
        rooms: Mapping[str, float],
    ) -> None:
        self.streaming = REAL_STREAMING
        self._rooms = rooms
        self._rooms_number = {phone: zlib.crc32(phone.encode()) % ROOMS_NUMBERS for phone in rooms}
        assert len(set(self._rooms_number.values())) == len(rooms), f"two of {set(rooms)} would share a room"
        self._script = script
        self._fails_at_beat = fails_at_beat
        self.builds = builds
        speakers = set(said.speaker for said in script)
        self._persons_number = {speaker: zlib.crc32(speaker.encode()) % PERSONS_NUMBERS for speaker in speakers}
        assert len(set(self._persons_number.values())) == len(speakers), f"two of {speakers} would sound alike"

    async def trip(self, windows: Sequence[Window], hear: Callable[[], list[Heard]]) -> Trip:
        if any(window.beat == self._fails_at_beat for window in windows):
            raise ModelsFailed(f"the scripted models fail at beat {self._fails_at_beat}")
        owed = sum(window.diarizer_owed for window in windows) / RATE
        transcribing = (
            TRANSCRIBING_GPU_SECONDS_PER_PHONE_SECOND * sum(window.diarizer_owed for window in windows) / RATE
        )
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
            murmured = torch.zeros(frames_per_step, len(speakers))
            for said in self._lines(step.phone):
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
        # A speaker's own number is chosen by their name alone, so they sound alike in every script and session.
        speaker = self._speakers(stretch.phone)[stretch.speaker]
        seed = f"{stretch.phone} {speaker} {stretch.starts_at} {len(stretch.samples)}"
        heard = torch.randn(ROOMS - STRETCHS_OWN, generator=torch.Generator().manual_seed(zlib.crc32(seed.encode())))
        person = self._persons_number[speaker]
        values = torch.zeros(VOICEPRINT_NUMBERS)
        values[0] = math.sqrt(EVERYONE_SHARE)
        if self._unsure(stretch, speaker):
            values[1 + person] = math.sqrt(VOICE_UNSURE_PERSON_SHARE)
            values[1 + PERSONS_NUMBERS + person] = math.sqrt(VOICE_UNSURE_SHARE)
            values[STRETCHS_OWN:ROOMS] = math.sqrt(VOICE_UNSURE_STRETCH_SHARE) * heard / heard.norm()
        else:
            values[1 + person] = math.sqrt(PERSON_SHARE)
            values[STRETCHS_OWN:ROOMS] = math.sqrt(STRETCH_SHARE) * heard / heard.norm()
        if room := self._rooms.get(stretch.phone, 0.0):
            values *= math.sqrt(1 - room)
            values[ROOMS + self._rooms_number[stretch.phone]] = math.sqrt(room)
        return Voiceprint(tuple(values.tolist()))

    def _unsure(self, stretch: Stretch, speaker: str) -> bool:
        """Whether `stretch`, of `speaker`, lies mostly within a voice_unsure line of theirs its Phone hears."""
        ends_at = stretch.starts_at + len(stretch.samples) / RATE
        within = sum(
            max(0.0, min(ends_at, said.end) - max(stretch.starts_at, said.at))
            for said in self._lines(stretch.phone)
            if said.speaker == speaker and said.voice_unsure
        )
        return within > (ends_at - stretch.starts_at) / 2

    def transcribe(self, windows: Sequence[Window]) -> list[tuple[tuple[Guess, ...], ...]]:
        return [self._transcribe(window) for window in windows]

    def _transcribe(self, window: Window) -> tuple[tuple[Guess, ...], ...]:
        ends_at = window.starts_at + len(window.samples) / RATE
        # Each heard word's loudness, start, spellings in guess order, whether unsure, and how much less likely.
        words: list[tuple[float, float, tuple[str, ...], bool, float]] = []
        for said in self._lines(window.phone):
            misheard = said.misheard_by.get(window.phone)
            spellings = list(zip(*(spelt.split() for spelt in (misheard, said.words) if spelt), strict=True))
            for number, spelt in enumerate(spellings):
                start = said.at + number * WORD_SECONDS
                if window.starts_at <= start and start + WORD_SECONDS <= ends_at and self._sounds(window, start):
                    doubt = (MISHEARD if misheard and spelt[0] != spelt[-1] else 0.0) + MUMBLED * said.mumbled
                    words.append((said.heard_by[window.phone], start, spelt, said.unsure, doubt))
        moments: list[tuple[Guess, ...]] = []
        for number in range(int((ends_at - window.starts_at) / MOMENT_SECONDS)):
            start = window.starts_at + number * MOMENT_SECONDS
            guesses: tuple[Guess, ...] = (Guess("", 0.0),)
            # Quietest first, so that where words overlap, the louder is guessed.
            for _, word_start, spelt, unsure, doubt in sorted(words, key=lambda word: word[0]):
                if word_start <= start < word_start + WORD_SECONDS:
                    guesses = self._guesses(spelt, int((start - word_start) / MOMENT_SECONDS), unsure)
                    guesses = tuple(Guess(guess.spelling, guess.score - doubt) for guess in guesses)
            moments.append(guesses)
        return tuple(moments)

    @staticmethod
    def _guesses(spellings: tuple[str, ...], moment: int, unsure: bool) -> tuple[Guess, ...]:
        """The guesses, likeliest first, at the `moment`th moment of a word the speech model spells as `spellings`,
        the last as its line's words spell it, which it is `unsure` of or not."""
        if moment == LETTER_MOMENTS:
            return (Guess(" ", 0.0), Guess("", -10.0))
        letters = len(spellings[0])
        letter = moment * letters // LETTER_MOMENTS
        # The letter's first moment, letter * LETTER_MOMENTS / letters rounded up; there nothing is guessed if the
        # letter repeats the one before, so both are written.
        first = math.ceil(letter * LETTER_MOMENTS / letters)
        guesses = [
            "" if moment == first and letter and spelt[letter] == spelt[letter - 1] else spelt[letter]
            for spelt in spellings
        ]
        nearly = guesses[-1] if unsure else None
        return tuple(
            Guess(spelling, 0.0 if not rank else -UNSURE if spelling == nearly else -10.0 * rank)
            for rank, spelling in enumerate(dict.fromkeys([*guesses, ""]))
        )

    @staticmethod
    def _sounds(window: Window, start: float) -> bool:
        first = round((start - window.starts_at) * RATE)
        word = window.samples[first : first + round(WORD_SECONDS * RATE)]
        hundredths = word.reshape(-1, RATE // 100)
        return bool((hundredths.square().mean(dim=1).sqrt() >= SOUND).all())
