import functools
import math
import zlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

import numpy as np
import numpy.typing as npt
import torch

from voicewell.session.hearing.build import DIARIZER_FRAME_SAMPLES, RATE
from voicewell.session.hearing.listener import DiarizerStep, Heard, Streaming, Stretch

_WORD_SECONDS = 0.5
_SOUND = 0.01
_REAL_SPEAKERS = 8
_SOUND_RATE = 48_000
_WAY_NUMBERS = 400
_EVERYONE_SHARE = 0.15
_PERSON_SHARE = 0.6
_STRETCH_SHARE = 0.25


@dataclass(frozen=True)
class Said:
    speaker: str
    at: float
    words: str
    heard_by: Mapping[str, float] | float
    misheard_as: str | None = None
    unlike_themselves: float = 0.0

    @property
    def end(self) -> float:
        return self.at + len(self.words.split()) * _WORD_SECONDS

    def loudness(self, phone: str) -> float:
        return self.heard_by.get(phone, 0) if isinstance(self.heard_by, Mapping) else self.heard_by


def sound_at(
    script: Sequence[Said], phone: str, background: float = 0.0
) -> Callable[[int, npt.NDArray[np.float64]], npt.NDArray[np.int16]]:

    def hears(_first: int, at: npt.NDArray[np.float64]) -> npt.NDArray[np.int16]:
        times = torch.from_numpy(at)
        sound = background * _voice(f"the hiss of Phone {phone}", times)
        for said in script:
            if loudness := said.loudness(phone):
                talking = (times >= said.at) & (times < said.end)
                sound += talking * loudness * _voice(f"{said.speaker} {said.words}", times - said.at)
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


class _ModelsFailed(Exception):
    pass


class FakeListener:
    def __init__(self, script: Sequence[Said], *, fails_from: float = math.inf) -> None:
        self.streaming = Streaming(frames_per_step=72, first_chunk=16_680, chunk=17_040, reach_back=256)
        self._script = script
        self._fails_from = fails_from
        self.settled_through: list[Stretch] = []

    def forget(self, phone: str) -> None:
        pass

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        if any(step.starts_at >= self._fails_from for step in steps):
            raise _ModelsFailed("the scripted models fail")
        return [self._chances(step) for step in steps]

    async def live(self, stretches: Sequence[Stretch]) -> list[Heard]:
        return [Heard(self._words(stretch), (), self._voiceprint(stretch)) for stretch in stretches]

    async def settled(self, turns: Sequence[Sequence[Stretch]]) -> list[Heard]:
        self.settled_through += [stretch for turn in turns for stretch in turn]
        misheard = {said.words: said.misheard_as for said in self._script if said.misheard_as is not None}
        heard = [await self.live(turn) for turn in turns]
        return [
            replace(
                clearest,
                other_hearings=(
                    *(misheard.get(each.words, each.words) for each in (*others, clearest)),
                    *(each.words for each in others),
                ),
            )
            for *others, clearest in heard
        ]

    def _lines(self, phone: str) -> list[Said]:
        return [said for said in self._script if said.loudness(phone)]

    def _chances(self, step: DiarizerStep) -> torch.Tensor:
        frame_seconds = DIARIZER_FRAME_SAMPLES / RATE
        frames = step.starts_at + torch.arange(self.streaming.frames_per_step, dtype=torch.float64) * frame_seconds
        chances = torch.zeros(len(frames), _REAL_SPEAKERS)
        lines = self._lines(step.phone)
        speakers = list(dict.fromkeys(said.speaker for said in lines))
        for said in lines:
            chances[(frames >= said.at) & (frames < said.end), speakers.index(said.speaker) % _REAL_SPEAKERS] = 1.0
        return chances

    def _voiceprint(self, stretch: Stretch) -> tuple[float, ...]:
        talked: dict[tuple[str, float], float] = {}
        for said in self._lines(stretch.phone):
            for start, end in stretch.alone:
                since, to = stretch.starts_at + start / RATE, stretch.starts_at + end / RATE
                within = max(0.0, min(to, said.end) - max(since, said.at))
                sounds = said.speaker, said.unlike_themselves
                talked[sounds] = talked.get(sounds, 0.0) + within * said.loudness(stretch.phone)
        speaker, unlike = max(talked, key=talked.__getitem__)
        usual, other = _way(speaker, _PERSON_SHARE), _way(f"{speaker} unlike themselves", _PERSON_SHARE)
        person = math.sqrt(1 - unlike) * usual + math.sqrt(unlike) * other
        own = f"{stretch.phone} {speaker} {stretch.starts_at} {len(stretch.samples)}"
        return (math.sqrt(_EVERYONE_SHARE), *torch.cat([person, _way(own, _STRETCH_SHARE)]).tolist())

    def _words(self, stretch: Stretch) -> str:
        words = [
            (said.at + number * _WORD_SECONDS, word)
            for said in self._lines(stretch.phone)
            for number, word in enumerate(said.words.split())
        ]
        return " ".join(word for start, word in sorted(words) if self._sounds(stretch, start))

    @staticmethod
    def _sounds(stretch: Stretch, start: float) -> bool:
        first = round((start - stretch.starts_at) * RATE)
        middle = stretch.samples[max(0, first + RATE // 10) : max(0, first + RATE * 4 // 10)]
        return len(middle) == RATE * 3 // 10 and bool(middle.square().mean().sqrt() >= _SOUND)
