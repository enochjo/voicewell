import asyncio
import functools
import math
import zlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import override

import numpy as np
import numpy.typing as npt
import torch

from voicewell.session.hearing.beats import Beat
from voicewell.session.hearing.build import DIARIZER_FRAME_SAMPLES, RATE
from voicewell.session.hearing.listener import Guess, Heard, SpeakerTurn, Spent, Trip, Voiceprint, Window
from voicewell.session.hearing.listener.listening import DiarizerStep, Listening, Streaming, Stretch

WORD_SECONDS = 0.5
_MOMENT_SECONDS = 1 / 64
_LETTER_MOMENTS = round(WORD_SECONDS / _MOMENT_SECONDS) - 1
_SOUND = 0.01
_LISTENING_GPU_SECONDS_PER_PHONE_SECOND = 0.04
_TRANSCRIBING_GPU_SECONDS_PER_PHONE_SECOND = 0.05
_TALKING_AT_ONCE = 0.6
_REAL_STREAMING = Streaming(
    DIARIZER_FRAME_SAMPLES, frames_per_step=72, first_chunk=16_680, chunk=17_040, reach_back=256
)
_REAL_SPEAKERS = 8
_SOUND_RATE = 48_000
_WAY_NUMBERS = 400
_EVERYONE_SHARE = 0.15
_PERSON_SHARE = 0.45
_STRETCH_SHARE = 0.4
_VOICE_UNSURE_PERSON_SHARE = 0.4
_VOICE_UNSURE_SHARE = 0.15
_VOICE_UNSURE_STRETCH_SHARE = 0.3
_TAKING_TURNS = 4


@dataclass(frozen=True)
class Said:
    speaker: str
    at: float
    words: str
    heard_by: Mapping[str, float] | float
    voice_unsure: bool = False
    murmured_over: float = 0.0
    marked: bool = True

    @property
    def end(self) -> float:
        return self.at + len(self.words.split()) * WORD_SECONDS

    def loudness(self, phone: str) -> float:
        return self.heard_by.get(phone, 0) if isinstance(self.heard_by, Mapping) else self.heard_by


class FakeListener(Listening):
    def __init__(
        self,
        script: Sequence[Said],
        builds: tuple[str, ...],
        fails_at_beat: int | None = None,
    ) -> None:
        super().__init__(_ScriptedModels(script, builds, fails_at_beat))
        self.answers = asyncio.Event()
        self.answers.set()
        self.only_turns_a_beat: int | None = None

    @override
    async def hear(self, windows: Sequence[Window]) -> Trip:
        if self.only_turns_a_beat is None:
            trip = await super().hear(windows)
        else:
            turns = {window.beat: _turns(window.beat, how_many=self.only_turns_a_beat) for window in windows}
            trip = Trip(tuple(Heard(window.phone, (), turns[window.beat], ()) for window in windows), None)
        await self.answers.wait()
        return trip


def _turns(beat: int, *, how_many: int) -> tuple[SpeakerTurn, ...]:
    since, to = Beat(beat - 1).middle_to, Beat(beat).middle_to
    each = (to - since) / how_many
    starts = [since + number * each for number in range(how_many)]
    return tuple(
        SpeakerTurn(number % _TAKING_TURNS, start, start + each / 2, _one_of_those_taking_turns(number % _TAKING_TURNS))
        for number, start in enumerate(starts)
    )


def _one_of_those_taking_turns(speaker: int) -> Voiceprint:
    return Voiceprint(tuple(float(speaker == other) for other in range(_TAKING_TURNS)))


class _ModelsFailed(Exception):
    pass


def sound_at(
    script: Sequence[Said], phone: str, background: float = 0.0
) -> Callable[[int, npt.NDArray[np.float64]], npt.NDArray[np.int16]]:

    def hears(_first: int, at: npt.NDArray[np.float64]) -> npt.NDArray[np.int16]:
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
    generator = torch.Generator().manual_seed(zlib.crc32(f"{speaker} {second}".encode()))
    return torch.randn(_SOUND_RATE, generator=generator, dtype=torch.float64)


def _voice(speaker: str, times: torch.Tensor) -> torch.Tensor:
    places = times * _SOUND_RATE
    first = places.floor().long()
    from_second = int(first.min()) // _SOUND_RATE
    seconds = range(from_second, int(first.max()) // _SOUND_RATE + 2)
    sound = torch.cat([_hiss(speaker, second) for second in seconds])
    first -= from_second * _SOUND_RATE
    between = places - places.floor()
    sounds: torch.Tensor = sound[first] * (1 - between) + sound[first + 1] * between
    return sounds


def _way(of: str, share: float) -> torch.Tensor:
    way = torch.randn(_WAY_NUMBERS, generator=torch.Generator().manual_seed(zlib.crc32(of.encode())))
    shared: torch.Tensor = math.sqrt(share) * way / way.norm()
    return shared


class _ScriptedModels:
    def __init__(
        self,
        script: Sequence[Said],
        builds: tuple[str, ...],
        fails_at_beat: int | None,
    ) -> None:
        self.streaming = _REAL_STREAMING
        self._script = script
        self._fails_at_beat = fails_at_beat
        self.builds = builds

    async def trip(self, windows: Sequence[Window], hear: Callable[[], tuple[Heard, ...]]) -> Trip:
        if any(window.beat == self._fails_at_beat for window in windows):
            raise _ModelsFailed(f"the scripted models fail at beat {self._fails_at_beat}")
        owed = sum(window.diarizer_owed for window in windows) / RATE
        transcribing = _TRANSCRIBING_GPU_SECONDS_PER_PHONE_SECOND * owed
        gpu = _LISTENING_GPU_SECONDS_PER_PHONE_SECOND * owed + transcribing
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
        return [said for said in self._script if said.loudness(phone)]

    def _marked(self, phone: str) -> list[Said]:
        return [said for said in self._lines(phone) if said.marked]

    def _speakers(self, phone: str) -> list[str]:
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
            heard = torch.maximum(torch.where(at_once, talking * _TALKING_AT_ONCE, talking), murmured)
            chances.append(torch.nn.functional.pad(heard, (0, _REAL_SPEAKERS - len(speakers))))
        return chances

    def voiceprints(self, stretches: Sequence[Stretch]) -> list[Voiceprint]:
        return [self._voiceprint(stretch) for stretch in stretches]

    def _voiceprint(self, stretch: Stretch) -> Voiceprint:
        speaker = self._speakers(stretch.phone)[stretch.speaker]
        own = f"{stretch.phone} {speaker} {stretch.starts_at} {len(stretch.samples)}"
        if self._unsure(stretch, speaker):
            person, unsure, stretchs = _VOICE_UNSURE_PERSON_SHARE, _VOICE_UNSURE_SHARE, _VOICE_UNSURE_STRETCH_SHARE
        else:
            person, unsure, stretchs = _PERSON_SHARE, 0.0, _STRETCH_SHARE
        ways = (_way(speaker, person), _way(speaker, unsure), _way(own, stretchs))
        return Voiceprint((math.sqrt(_EVERYONE_SHARE), *torch.cat(ways).tolist()))

    def _unsure(self, stretch: Stretch, speaker: str) -> bool:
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
        words: list[tuple[float, float, str]] = []
        for said in self._lines(window.phone):
            for number, word in enumerate(said.words.split()):
                start = said.at + number * WORD_SECONDS
                if window.starts_at <= start and start + WORD_SECONDS <= ends_at and self._sounds(window, start):
                    words.append((said.loudness(window.phone), start, word))
        moments: list[tuple[Guess, ...]] = []
        for number in range(int((ends_at - window.starts_at) / _MOMENT_SECONDS)):
            start = window.starts_at + number * _MOMENT_SECONDS
            guesses: tuple[Guess, ...] = (Guess("", 0.0),)
            for _, word_start, word in sorted(words, key=lambda word: word[0]):
                if word_start <= start < word_start + WORD_SECONDS:
                    guesses = self._guesses(word, int((start - word_start) / _MOMENT_SECONDS))
            moments.append(guesses)
        return tuple(moments)

    @staticmethod
    def _guesses(word: str, moment: int) -> tuple[Guess, ...]:
        if moment == _LETTER_MOMENTS:
            return (Guess(" ", 0.0), Guess("", -10.0))
        letters = len(word)
        letter = moment * letters // _LETTER_MOMENTS
        begins = moment == math.ceil(letter * _LETTER_MOMENTS / letters)
        if begins and letter and word[letter] == word[letter - 1]:
            return (Guess("", 0.0),)
        return (Guess(word[letter], 0.0), Guess("", -10.0))

    @staticmethod
    def _sounds(window: Window, start: float) -> bool:
        first = round((start - window.starts_at) * RATE)
        word = window.samples[first : first + round(WORD_SECONDS * RATE)]
        hundredths = word.reshape(-1, RATE // 100)
        return bool((hundredths.square().mean(dim=1).sqrt() >= _SOUND).all())
