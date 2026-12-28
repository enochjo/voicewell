import functools
import math
import zlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
import torch

from voicewell.session.hearing.listener import DiarizerStep, EndedTurn, Heard, RecordingId, Streaming, Stretch

_WORD_SECONDS = 0.5
_INTO_A_WORD_SECONDS = 0.125
_TELLS_A_WORD_SECONDS = 0.25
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
    unlike_everyone: bool = False

    @property
    def end(self) -> float:
        return self.at + len(self.words.split()) * _WORD_SECONDS

    def loudness(self, recording: str) -> float:
        return self.heard_by.get(recording, 0) if isinstance(self.heard_by, Mapping) else self.heard_by


def sound_at(
    script: Sequence[Said], recording: str, background: float = 0.0
) -> Callable[[npt.NDArray[np.float64]], npt.NDArray[np.int16]]:

    def hears(at: npt.NDArray[np.float64]) -> npt.NDArray[np.int16]:
        times = torch.from_numpy(at)
        sound = background * _voice(f"the hiss of Phone {recording}", times)
        for said in script:
            if loudness := said.loudness(recording):
                talking = (times >= said.at) & (times < said.end)
                sound += talking * loudness * _voice(f"{said.speaker} {said.words}", times - said.at)
        return (sound * 32767).round().short().numpy()

    return hears


@functools.lru_cache(maxsize=512)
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
        self.streaming = Streaming(
            frame_samples=160, frames_per_step=72, first_chunk=16_680, chunk=17_040, reach_back=256
        )
        self._script = script
        self._fails_from = fails_from
        self._phones: dict[str, str] = {}

    def knows(self, phone: str, *, audio_key: str) -> None:
        self._phones[audio_key] = phone

    def forget(self, recording: RecordingId) -> None:
        pass

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        if any(step.starts_at >= self._fails_from for step in steps):
            raise _ModelsFailed("the scripted models fail")
        return [self._chances(step) for step in steps]

    async def live(self, stretches: Sequence[Stretch]) -> list[Heard | None]:
        return [
            Heard.in_words(best_last=[self._words(stretch)], voiceprint=self._voiceprint(stretch))
            for stretch in stretches
        ]

    async def settled(self, turns: Sequence[EndedTurn]) -> list[Heard | None]:
        misheard = {said.words: said.misheard_as for said in self._script if said.misheard_as is not None}
        settled = []
        for turn in turns:
            words = [self._words(stretch) for stretch in turn.clearest_last]
            hearings = [*(misheard.get(each, each) for each in words), *words]
            settled.append(Heard.in_words(best_last=hearings, voiceprint=self._voiceprint(turn.clearest)))
        return settled

    def _heard_as(self, recording: RecordingId) -> str:
        phone = self._phones.get(recording.audio_key, recording.audio_key)
        return phone if recording.number == 1 else f"{phone} {recording.number}"

    def _lines(self, recording: RecordingId) -> list[Said]:
        phone = self._heard_as(recording)
        return [said for said in self._script if said.loudness(phone)]

    def _chances(self, step: DiarizerStep) -> torch.Tensor:
        frame_seconds = self.streaming.seconds(1)
        frames = step.starts_at + torch.arange(self.streaming.frames_per_step, dtype=torch.float64) * frame_seconds
        chances = torch.zeros(len(frames), _REAL_SPEAKERS)
        lines = self._lines(step.recording)
        speakers = list(dict.fromkeys(said.speaker for said in lines))
        for said in lines:
            chances[(frames >= said.at) & (frames < said.end), speakers.index(said.speaker) % _REAL_SPEAKERS] = 1.0
        return chances

    def _voiceprint(self, stretch: Stretch) -> tuple[float, ...]:
        talked: dict[tuple[str, float, bool], float] = {}
        phone = self._heard_as(stretch.recording)
        for said in self._lines(stretch.recording):
            for piece in stretch.alone:
                within = piece.within(said.at, to=said.end).seconds
                sounds = said.speaker, said.unlike_themselves, said.unlike_everyone
                talked[sounds] = talked.get(sounds, 0.0) + within * said.loudness(phone)
        speaker, unlike, unlike_everyone = max(talked, key=talked.__getitem__)
        usual, other = _way(speaker, _PERSON_SHARE), _way(f"{speaker} unlike themselves", _PERSON_SHARE)
        person = math.sqrt(1 - unlike) * usual + math.sqrt(unlike) * other
        own = f"{phone} {speaker} {stretch.whole.starts_at} {stretch.whole.seconds}"
        everyone = -math.sqrt(_EVERYONE_SHARE) if unlike_everyone else math.sqrt(_EVERYONE_SHARE)
        return (everyone, *torch.cat([person, _way(own, _STRETCH_SHARE)]).tolist())

    def _words(self, stretch: Stretch) -> str:
        words = [
            (said.at + number * _WORD_SECONDS, word)
            for said in self._lines(stretch.recording)
            for number, word in enumerate(said.words.split())
        ]
        return " ".join(word for start, word in sorted(words) if self._sounds(stretch, start))

    @staticmethod
    def _sounds(stretch: Stretch, start: float) -> bool:
        middle = stretch.whole.within(
            start + _INTO_A_WORD_SECONDS, to=start + _INTO_A_WORD_SECONDS + _TELLS_A_WORD_SECONDS
        )
        return middle.seconds >= _TELLS_A_WORD_SECONDS and bool(middle.samples.square().mean().sqrt() >= _SOUND)
