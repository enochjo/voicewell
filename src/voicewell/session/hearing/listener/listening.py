"""Listening: the Listener's own rules, from what its three models put out to what the Listener answers, and
the Models' seam, the port inside the Listener through which they are asked. The GPU listener is Listening over the
real models, its adapter beside it; the Listener's fake is Listening over scripted ones."""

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

# Raised with every change to what Listening answers for the same model outputs, which makes all Stored model outputs stale.
LISTENING_VERSION = 1


@dataclass(frozen=True)
class Streaming:
    """How the Diarizer steps through one Phone's audio at RATE: frames of `frame_samples`, `frames_per_step` to a step.
    The first step hears the first `first_chunk` samples; each later one hears `chunk` from `reach_back` before its
    first frame. A step is heard once all its samples have arrived, so what it hears ahead is the Diarizer's lag."""

    frame_samples: int
    frames_per_step: int
    first_chunk: int
    chunk: int
    reach_back: int


@dataclass(frozen=True)
class DiarizerStep:
    """One streaming step of Phone `phone`'s audio: the samples it hears, the Phone's frame its first frame is, and
    where that frame starts on the session's clock, in seconds from the session's start."""

    phone: str
    samples: torch.Tensor
    first_frame: int
    starts_at: float


@dataclass(frozen=True)
class Stretch:
    """A stretch of Phone `phone`'s audio over which the Diarizer heard its speaker `speaker` talking: its samples, at
    RATE, and where the first starts on the session's clock, in seconds from the session's start."""

    phone: str
    speaker: int
    samples: torch.Tensor
    starts_at: float


class Models(Protocol):
    """The Models' seam: the Listener's three models, asked for what they put out, before any of the Listener's
    rules."""

    # Each model's build in words, the speech model's, the Diarizer's, then the voiceprint model's; the same models
    # always give the same builds.
    builds: tuple[str, ...]
    # How the Diarizer steps through each Phone's audio.
    streaming: Streaming

    async def trip(self, windows: Sequence[Window], hear: Callable[[], list[Heard]]) -> Trip:
        """One Shared trip of `windows`: what `hear` heard, and how the machine spent the trip. The models are asked
        only within `hear`, which may run off the event loop; trips never overlap."""
        ...

    def transcribe(self, windows: Sequence[Window]) -> list[tuple[tuple[Guess, ...], ...]]:
        """For each of `windows`, the speech model's guesses at each of its moments, spread evenly over the window,
        likeliest first with log scores, a spelling maybe repeated; a window too short to hear has none."""
        ...

    def diarize(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        """For each of `steps`, each of its Phone's speakers' chance of talking in each frame, a row per frame. `steps`
        holds at most one step per Phone, the one after that Phone's last."""
        ...

    def voiceprints(self, stretches: Sequence[Stretch]) -> list[Voiceprint]:
        """The voiceprint of each of `stretches`, in order, each heard alone, so what else a trip carries never
        changes it."""
        ...


class Listening:
    """A Listener that hears through `models`, each Phone with a Diarizer stream of its own. A Phone's audio after its
    last full streaming step is never diarized, as the Listener isn't told when a Recording ends. Talking that runs on
    is one turn per step; a turn's voiceprint is over its speaker's unbroken talking up to its end, as far back as its
    window holds, and at least SHORTEST_VOICEPRINT long."""

    def __init__(self, models: Models) -> None:
        self._models = models
        self.builds = models.builds
        self._streams: dict[str, _DiarizerStream] = {}

    async def hear(self, windows: Sequence[Window]) -> Trip:
        return await self._models.trip(windows, lambda: self._heard(windows))

    def _heard(self, windows: Sequence[Window]) -> list[Heard]:
        guesses = self._guesses(windows)
        talks, chances = self._talks(windows)
        turns = self._with_voiceprints(windows, talks)
        return [
            Heard(window.phone, guessed, turned, chanced)
            for window, guessed, turned, chanced in zip(windows, guesses, turns, chances, strict=True)
        ]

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

    def _talks(self, windows: Sequence[Window]) -> tuple[list[list["_Talk"]], list[tuple[DiarizerChances, ...]]]:
        """Each window's Turns before their voiceprints, and the chances they came from."""
        talks: list[list[_Talk]] = [[] for _ in windows]
        chances: list[list[DiarizerChances]] = [[] for _ in windows]
        # Each Phone's steps, with its stream and the place of the window that completed each.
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
        return talks, [tuple(each) for each in chances]

    def _with_voiceprints(
        self, windows: Sequence[Window], talks: Sequence[Sequence["_Talk"]]
    ) -> list[tuple[SpeakerTurn, ...]]:
        """Each window's `talks` as turns, each with the voiceprint of its stretch of the window's audio."""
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
    """`likeliest`, likeliest first, with each spelling once, at its likeliest token's score."""
    spelt: dict[str, float] = {}
    for spelling, score in likeliest:
        spelt.setdefault(spelling, score)
    return tuple(Guess(spelling, score) for spelling, score in spelt.items())


class _DiarizerStream:
    """One Phone's Diarizer stream: the audio it is owed, cut into the Diarizer's streaming steps, where on the
    session's clock its frames fall, and each speaker's talking carried on from one step to the next."""

    def __init__(self, phone: str, streaming: Streaming) -> None:
        self._phone = phone
        self._streaming = streaming
        self._audio = torch.zeros(0)
        # The number, in the stream, of the first sample still held, and of the sample after the last received.
        self._audio_from = 0
        self._received = 0
        # The first frame of the next step.
        self._next_frame = 0
        # Where on the session's clock each window's owed audio began: its number in the stream, and its time.
        self._anchors: list[tuple[int, float]] = []
        # For each speaker, the frame their last turn ended at, and where on the session's clock they began talking
        # without a break up to it.
        self._talking: dict[int, tuple[int, float]] = {}

    def steps(self, window: Window) -> list[DiarizerStep]:
        """The steps the audio `window` owes the Diarizer completes, in order."""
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
        """Where the start of the stream's `frame` falls on the session's clock, in seconds from the session's start:
        placed by the window whose owed audio held it."""
        sample = frame * self._streaming.frame_samples
        received, at = self._anchors[bisect.bisect_right(self._anchors, sample, key=lambda anchor: anchor[0]) - 1]
        return at + (sample - received) / RATE

    def talks(self, step: DiarizerStep, chances: torch.Tensor) -> list["_Talk"]:
        """Every stretch of `step`, the one after the last asked of, in which its `chances` have a speaker talking, with when
        they began talking unbroken up to its end."""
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
        """`step`'s `chances`, placed on the session's clock."""
        ends_at = self._time(step.first_frame + len(chances))
        return DiarizerChances(step.starts_at, ends_at, tuple(tuple(frame) for frame in chances.tolist()))


class _Talk(NamedTuple):
    """A Turn on the session's clock before its voiceprint, and where its speaker began talking without a
    break up to its end."""

    speaker: int
    start: float
    end: float
    since: float
