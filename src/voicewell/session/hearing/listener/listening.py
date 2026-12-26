import bisect
import itertools
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import NamedTuple, Protocol

import torch

from voicewell.session.hearing.build import RATE, SHORTEST_VOICEPRINT, TALKING
from voicewell.session.hearing.listener import (
    DiarizerChances,
    Guess,
    Guesses,
    Heard,
    SpeakerTurn,
    Trip,
    Voiceprint,
    Window,
)

LISTENING_VERSION = 1


@dataclass(frozen=True)
class Streaming:
    frame_samples: int
    frames_per_step: int
    first_chunk: int
    chunk: int
    reach_back: int


@dataclass(frozen=True)
class DiarizerStep:
    phone: str
    samples: torch.Tensor
    first_frame: int
    starts_at: float


@dataclass(frozen=True)
class Stretch:
    phone: str
    speaker: int
    samples: torch.Tensor
    starts_at: float


class Models(Protocol):
    builds: tuple[str, ...]
    streaming: Streaming

    async def trip(self, windows: Sequence[Window], hear: Callable[[], tuple[Heard, ...]]) -> Trip: ...

    def transcribe(self, windows: Sequence[Window]) -> list[tuple[tuple[Guess, ...], ...]]: ...

    def diarize(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]: ...

    def voiceprints(self, stretches: Sequence[Stretch]) -> list[Voiceprint]: ...


class Listening:
    def __init__(self, models: Models) -> None:
        self._models = models
        self.builds = models.builds
        self._streams: dict[str, _DiarizerStream] = {}

    async def hear(self, windows: Sequence[Window]) -> Trip:
        return await self._models.trip(windows, lambda: self._heard(windows))

    def heard_to_the_end(self, phone: str) -> None:
        self._streams.pop(phone, None)

    def _heard(self, windows: Sequence[Window]) -> tuple[Heard, ...]:
        guesses = self._guesses(windows)
        diarized = self._diarized(windows)
        turns = self._with_voiceprints(windows, [each.talks for each in diarized])
        return tuple(
            Heard(window.phone, guessed, turned, each.chances)
            for window, guessed, turned, each in zip(windows, guesses, turns, diarized, strict=True)
        )

    def _guesses(self, windows: Sequence[Window]) -> list[tuple[Guesses, ...]]:
        guesses: list[tuple[Guesses, ...]] = []
        for window, ranked in zip(windows, self._models.transcribe(windows), strict=True):
            moment = len(window.samples) / RATE / max(len(ranked), 1)
            guesses.append(
                tuple(
                    Guesses(
                        window.starts_at + n * moment,
                        window.starts_at + (n + 1) * moment,
                        _each_spelling_once(likeliest),
                    )
                    for n, likeliest in enumerate(ranked)
                )
            )
        return guesses

    def _diarized(self, windows: Sequence[Window]) -> list["_Diarized"]:
        talks: list[list[_Talk]] = [[] for _ in windows]
        chances: list[list[DiarizerChances]] = [[] for _ in windows]
        owed: dict[str, list[tuple[int, _DiarizerStream, DiarizerStep]]] = {}
        for place, window in enumerate(windows):
            stream = self._streams.setdefault(window.phone, _DiarizerStream(window.phone, self._models.streaming))
            owed.setdefault(window.phone, []).extend((place, stream, step) for step in stream.steps(window))
        for one_each in itertools.zip_longest(*owed.values()):
            together = [step for step in one_each if step is not None]
            diarized = self._models.diarize([step for _, _, step in together])
            for (place, stream, step), frames in zip(together, diarized, strict=True):
                talks[place] += stream.talks(step, frames)
                chances[place].append(stream.placed(step, frames))
        return [_Diarized(tuple(talked), tuple(chanced)) for talked, chanced in zip(talks, chances, strict=True)]

    def _with_voiceprints(
        self, windows: Sequence[Window], talks: Sequence[Sequence["_Talk"]]
    ) -> list[tuple[SpeakerTurn, ...]]:
        stretches = []
        for window, talked in zip(windows, talks, strict=True):
            for talk in talked:
                end = max(round((talk.end - window.starts_at) * RATE), SHORTEST_VOICEPRINT)
                start = max(min(round((talk.since - window.starts_at) * RATE), end - SHORTEST_VOICEPRINT), 0)
                stretches.append(
                    Stretch(window.phone, talk.speaker, window.samples[start:end], window.starts_at + start / RATE)
                )
        voiceprints = iter(self._models.voiceprints(stretches))
        return [
            tuple(SpeakerTurn(talk.speaker, talk.start, talk.end, next(voiceprints)) for talk in talked)
            for talked in talks
        ]


def _each_spelling_once(likeliest: Sequence[Guess]) -> tuple[Guess, ...]:
    spelt: dict[str, float] = {}
    for spelling, score in likeliest:
        spelt.setdefault(spelling, score)
    return tuple(Guess(spelling, score) for spelling, score in spelt.items())


class _DiarizerStream:
    def __init__(self, phone: str, streaming: Streaming) -> None:
        self._phone = phone
        self._streaming = streaming
        self._audio = torch.zeros(0)
        self._audio_from = 0
        self._received = 0
        self._next_frame = 0
        self._anchors: list[tuple[int, float]] = []
        self._talking: dict[int, tuple[int, float]] = {}

    def steps(self, window: Window) -> list[DiarizerStep]:
        owed = window.samples[len(window.samples) - window.diarizer_owed :]
        self._anchors.append((self._received, window.starts_at + (len(window.samples) - len(owed)) / RATE))
        self._audio = torch.cat([self._audio, owed])
        self._received += len(owed)
        streaming = self._streaming
        steps: list[DiarizerStep] = []
        while True:
            frame = self._next_frame
            begin = self._chunk_start(frame)
            end = begin + (streaming.chunk if frame else streaming.first_chunk)
            if end > self._received:
                return steps
            samples = self._audio[begin - self._audio_from : end - self._audio_from]
            steps.append(DiarizerStep(self._phone, samples, frame, self._time(frame)))
            self._next_frame = frame + streaming.frames_per_step
            forget = self._chunk_start(self._next_frame)
            self._audio = self._audio[forget - self._audio_from :]
            self._audio_from = forget

    def _chunk_start(self, frame: int) -> int:
        return max(0, frame * self._streaming.frame_samples - self._streaming.reach_back)

    def _time(self, frame: int) -> float:
        sample = frame * self._streaming.frame_samples
        received, at = self._anchors[bisect.bisect_right(self._anchors, sample, key=lambda anchor: anchor[0]) - 1]
        return at + (sample - received) / RATE

    def talks(self, step: DiarizerStep, chances: torch.Tensor) -> list["_Talk"]:
        talking = chances > TALKING
        talks = []
        for speaker in range(talking.shape[1]):
            edges = torch.diff(torch.nn.functional.pad(talking[:, speaker].int(), (1, 1))).nonzero()[:, 0].tolist()
            for start, end in zip(edges[::2], edges[1::2], strict=True):
                first, last = step.first_frame + start, step.first_frame + end
                began = self._time(first)
                ended_at, since = self._talking.get(speaker, (-1, began))
                since = since if ended_at == first else began
                self._talking[speaker] = (last, since)
                talks.append(_Talk(speaker, began, self._time(last), since))
        return sorted(talks, key=lambda talk: (talk.start, talk.speaker))

    def placed(self, step: DiarizerStep, chances: torch.Tensor) -> DiarizerChances:
        ends_at = self._time(step.first_frame + len(chances))
        return DiarizerChances(step.starts_at, ends_at, tuple(tuple(frame) for frame in chances.tolist()))


class _Talk(NamedTuple):
    speaker: int
    start: float
    end: float
    since: float


@dataclass(frozen=True)
class _Diarized:
    talks: tuple[_Talk, ...]
    chances: tuple[DiarizerChances, ...]
