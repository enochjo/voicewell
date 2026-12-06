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
# How many seconds the fake's GPU works listening to each second of audio a trip owes the Diarizer, and transcribing
# each such second of a window it transcribes: made-up figures, so tests can work out a cost by hand.
LISTENING_GPU_SECONDS_PER_PHONE_SECOND = 0.04
TRANSCRIBING_GPU_SECONDS_PER_PHONE_SECOND = 0.05
# How much less likely, as a log score, the speech model finds the right letter than the misheard one at each moment of
# a line it is unsure of: little enough that a likelier word in the word list wins (ADR 122).
UNSURE = 0.5
# How much less likely, as a log score, the speech model finds every guess over a word its Phone mishears, so that a
# Phone that hears the word right is the more confident on it.
MISHEARD = 1.0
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
VOICEPRINT_NUMBERS = 264
EVERYONE_SHARE = 0.15
PERSON_SHARE = 0.45
STRETCH_SHARE = 0.4
# A voice_unsure line's voiceprints, as on short turns or in a noisy room, are made of four parts instead: the one every
# voice shares, a little of its person's own, a larger one of how its person sounds when unsure, and its stretch's own.
# So one person's unsure turns are about 0.95 alike, but each only about 0.36 like one of their other turns, short of
# the Transcript's line between voices; pooled, the two voices they make grow towards 0.48 alike. Values chosen, not
# measured, to lie either side of the Transcript's lines between voices and for joining them.
VOICE_UNSURE_PERSON_SHARE = 0.1
VOICE_UNSURE_SHARE = 0.7
VOICE_UNSURE_STRETCH_SHARE = 0.05
# How many numbers a person's own way may be, and as many how they sound when unsure: each person's one number is
# chosen by their name, so two names may share one and sound alike; a script that has two such people fails at once.
PERSONS_NUMBERS = 80
STRETCHS_OWN = 1 + 2 * PERSONS_NUMBERS
# The last numbers are rooms': each Phone given a room share has one of them, chosen by its name, as its room's own way,
# which every voiceprint it hears points partly along, as a Phone's microphone and spot in the room colour every voice
# it hears. A script whose two Phones with rooms would share one fails at once.
ROOMS_NUMBERS = 8
ROOMS = VOICEPRINT_NUMBERS - ROOMS_NUMBERS
# The Diarizer's chance of a missed_at_once line's speaker talking where another speaker talks over it: below the line
# at which a speaker is talking, so it hears only the other there. A value chosen, not measured.
MISSED_AT_ONCE = 0.3


@dataclass(frozen=True)
class Said:
    """One line of the fake's script: `speaker` says `words`, starting `at` seconds after the session's start, each word
    lasting half a second, one after the other. Each Phone in `heard_by`, by its name, hears it, at the loudness given,
    as a share of full scale; no other Phone hears it. A Phone's speech model's likeliest guesses spell the words as
    `words` does, unless `misheard_by` spells them otherwise for that Phone, letter for letter; then `words` spells its
    next guesses, far less likely, or, when the speech model is `unsure`, only a little less likely; and it is less sure
    of every guess over the words it mishears. A line whose `voice_unsure` is one the voiceprint model is unsure of, as a
    short turn or one in a noisy room: its voiceprints sound like how its speaker sounds when unsure more than like
    their other turns. A line `missed_at_once` is one the Diarizer misses wherever another speaker its Phone hears
    talks over it, as it misses a third to a half of two people at once (#526)."""

    speaker: str
    at: float
    words: str
    heard_by: Mapping[str, float]
    misheard_by: Mapping[str, str] = field(default_factory=dict)
    unsure: bool = False
    voice_unsure: bool = False
    missed_at_once: bool = False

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
    likeliest guess scores 0 and each next one 10 less, a speech model as sure of its words as the real one; but where
    it mishears a line it is unsure of, the letter the line's words spell scores only UNSURE less than the one misheard.
    Over a word its Phone mishears, every guess scores MISHEARD less again.

    The scripted Diarizer steps through each Phone's audio as the real Diarizer does, REAL_STREAMING, so it says who
    talked about a second behind the sound and never in a Phone's last second or so. It says a speaker talks in each
    frame that starts within a line its Phone hears, of every such line. A Phone's speakers are numbered from 0 in the
    order the script first gives them for that Phone. The scripted voiceprint model gives a voiceprint of the speaker a
    stretch is of, whichever Phone heard them, and of that stretch: one speaker's voiceprints are about 0.6 alike,
    moderately, and two speakers' about 0.15, faintly, so whether turns are one person's depends on where the line
    between them is drawn. A stretch mostly within a voice_unsure line has a voiceprint of how its speaker sounds when
    unsure: about 0.95 like their other unsure turns', and only about 0.36 like their other turns'. A Phone given a share
    in `rooms`, by its name, colours every voiceprint it hears with its room: that share of it points its room's own
    way, the rest as above, so one person sounds less alike on two Phones, and two people more alike on one. It gives `builds`
    as its models' builds, so a test can stand in for any. Where a missed_at_once line is talked over, the Diarizer
    gives its speaker a chance of MISSED_AT_ONCE, 0.3, and so hears only the other.

    When `separating`, the scripted separator pulls out of a window the voices of the two of its Phone's speakers who
    talk longest in it, each exactly as its Phone hears them, the one the Diarizer numbers later first; and the scripted
    speech model hears a voice so pulled out as it hears the window, but with its speaker louder than anyone else.

    Each trip says its GPU worked LISTENING_GPU_SECONDS_PER_PHONE_SECOND, 0.04 s, listening to each second of audio
    the trip's windows owed the Diarizer, and TRANSCRIBING_GPU_SECONDS_PER_PHONE_SECOND, 0.05 s, transcribing each such
    second of the windows transcribed, and spent nothing else. Given `fails_at_beat`, the models fail, raising ModelsFailed, in the trip
    that carries a window at that beat of the Hearing grid, counted from 1, as a GPU that fails mid-session does.
    """

    def __init__(
        self,
        script: Sequence[Said],
        builds: tuple[str, ...],
        fails_at_beat: int | None = None,
        separating: bool = False,
        rooms: Mapping[str, float] | None = None,
    ) -> None:
        super().__init__(_ScriptedModels(script, builds, fails_at_beat, rooms or {}), separating)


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
        # Each voice the separator last pulled out, by the object holding its audio, with whose voice it is.
        self._pulled_out: dict[int, tuple[torch.Tensor, str]] = {}

    async def trip(self, windows: Sequence[Window], hear: Callable[[], list[Heard]]) -> Trip:
        if any(window.beat == self._fails_at_beat for window in windows):
            raise ModelsFailed(f"the scripted models fail at beat {self._fails_at_beat}")
        owed = sum(window.diarizer_owed for window in windows) / RATE
        transcribing = (
            TRANSCRIBING_GPU_SECONDS_PER_PHONE_SECOND
            * sum(window.diarizer_owed for window in windows if window.transcribed)
            / RATE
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
            lines = self._lines(step.phone)
            for said in lines:
                talks = ((frames >= said.at) & (frames < said.end)).float()
                if said.missed_at_once and any(other.speaker != said.speaker for other in lines):
                    over = [
                        (frames >= other.at) & (frames < other.end) for other in lines if other.speaker != said.speaker
                    ]
                    talks[torch.stack(over).any(dim=0) & (talks > 0)] = MISSED_AT_ONCE
                column = speakers.index(said.speaker)
                talking[:, column] = torch.maximum(talking[:, column], talks)
            chances.append(talking)
        return chances

    def separate(self, windows: Sequence[Window]) -> list[tuple[torch.Tensor, torch.Tensor]]:
        self._pulled_out = {}
        pairs = []
        for window in windows:
            times = window.starts_at + torch.arange(len(window.samples), dtype=torch.float64) / RATE
            ends_at = float(times[-1])
            lines = self._lines(window.phone)
            longest = sorted(
                self._speakers(window.phone),
                key=lambda speaker: (
                    -sum(
                        max(0.0, min(ends_at, said.end) - max(window.starts_at, said.at))
                        for said in lines
                        if said.speaker == speaker
                    )
                ),
            )[:2]
            voices = []
            for speaker in sorted(longest, key=self._speakers(window.phone).index, reverse=True):
                voice = torch.zeros(len(window.samples), dtype=torch.float64)
                for said in lines:
                    if said.speaker == speaker:
                        talking = (times >= said.at) & (times < said.end)
                        voice += talking * said.heard_by[window.phone] * _voice(speaker, times)
                voice = voice.float()
                self._pulled_out[id(voice)] = (voice, speaker)
                voices.append(voice)
            pairs.append((voices[0], voices[1]))
        return pairs

    def voiceprints(self, stretches: Sequence[Stretch]) -> list[Voiceprint]:
        return [self._voiceprint(stretch) for stretch in stretches]

    def _voiceprint(self, stretch: Stretch) -> Voiceprint:
        # Every voiceprint points partly the way every voice shares, the first number's, partly its speaker's own way,
        # one number chosen by their name alone, so they sound alike in every script and session (#482), and partly its
        # stretch's own way, the rest of the numbers.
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
        _, pulled_out = self._pulled_out.get(id(window.samples), (None, None))
        # Each heard word's loudness, louder for a voice pulled out of the window, start, spellings in the order the
        # speech model guesses them, whether it is unsure of them, and how much less likely it finds every guess over it.
        words: list[tuple[tuple[bool, float], float, tuple[str, ...], bool, float]] = []
        for said in self._lines(window.phone):
            misheard = said.misheard_by.get(window.phone)
            spellings = list(zip(*(spelt.split() for spelt in (misheard, said.words) if spelt), strict=True))
            for number, spelt in enumerate(spellings):
                start = said.at + number * WORD_SECONDS
                if window.starts_at <= start and start + WORD_SECONDS <= ends_at and self._sounds(window, start):
                    doubt = MISHEARD if misheard and spelt[0] != spelt[-1] else 0.0
                    loudness = (said.speaker == pulled_out, said.heard_by[window.phone])
                    words.append((loudness, start, spelt, said.unsure, doubt))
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
