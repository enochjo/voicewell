"""Listening (ADR 121): the Listener's own rules, from what its three models put out to what the Listener answers, and
the Models' seam, the port inside the Listener through which they are asked. The GPU listener is Listening over the
real models, its adapter beside it; the Listener's fake is Listening over scripted ones."""

import bisect
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import NamedTuple, Protocol

import torch

from voicewell.hearing.listener import (
    RATE,
    DiarizerChances,
    Guess,
    Guesses,
    Heard,
    Separated,
    SpeakerTurn,
    Trip,
    Voiceprint,
    Window,
)

# Raised by hand with every change to what Listening answers for the same model outputs, which makes every Recorded
# hearing stale (ADR 141), as the converter's version is.
LISTENING_VERSION = 1
# Listening's version when it separates two voices where the Diarizer hears two people at once (spec #531), raised from
# LISTENING_VERSION as separating changes what it answers.
SEPARATING_VERSION = 2
# A Diarizer speaker is talking in a frame whose chance of it passes this, the Diarizer's own default.
TALKING = 0.5
# The shortest stretch, in samples, a voiceprint is taken over: 0.25 s. An unmeasured starting value (ADR 101), above
# the 0.11 s the voiceprint model needs to pool over at all; no measurement yet says how a shorter or longer one tells
# voices apart.
SHORTEST_VOICEPRINT = 4000


@dataclass(frozen=True)
class Streaming:
    """How the Diarizer hears one Phone's audio, in streaming steps, counting the Phone's audio at RATE from the first
    sample it owed the Diarizer. The Diarizer says who talked in frames of `frame_samples` samples each, numbered from
    0, and each step says it for the next `frames_per_step` of them. The first step hears the first `first_chunk`
    samples; every later step hears `chunk` samples, starting `reach_back` samples before its first frame. A step is
    heard once all its samples have arrived, and may hear past its last frame: what it hears ahead is the Diarizer's
    lag."""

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
    rules. Its one adapter loads the real models on a GPU and its one fake reads a script (ADR 150); no test enters
    here."""

    # Each model's build in words, the speech model's, the Diarizer's, then the voiceprint model's; the same models
    # always give the same builds.
    builds: tuple[str, ...]
    # How the Diarizer steps through each Phone's audio.
    streaming: Streaming

    async def trip(self, windows: Sequence[Window], hear: Callable[[], list[Heard]]) -> Trip:
        """One Shared trip of `windows`: what `hear`, which asks the models of them, heard, and how the machine
        that heard it spent the trip. The models are asked only from within `hear`, during a trip, which may run off
        the event loop; trips are asked one after another, never two at once."""
        ...

    def transcribe(self, windows: Sequence[Window]) -> list[tuple[tuple[Guess, ...], ...]]:
        """For each of `windows`, in order, the speech model's guesses at each of its moments, which spread evenly
        over the whole window: its likeliest tokens' spellings, likeliest first, each with its log score, spellings
        repeating where tokens are spelt the same. A window too short for the speech model to hear has no moments."""
        ...

    def diarize(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        """For each of `steps`, in order, the chance of each of its Phone's speakers talking in each of its frames, one
        row per frame and one column per speaker. `steps` holds at most one step of each Phone, each the step after
        that Phone's last heard, so the Diarizer's memory of each Phone's speakers carries on from its last step."""
        ...

    def voiceprints(self, stretches: Sequence[Stretch]) -> list[Voiceprint]:
        """The voiceprint of each of `stretches`, in order, each heard alone, so what else a trip carries never
        changes it."""
        ...

    def separate(self, windows: Sequence[Window]) -> list[tuple[torch.Tensor, torch.Tensor]]:
        """For each of `windows`, in order, the two voices the separator pulls out of its audio, in no order of their
        own, each as long as the window, at its level there, with a little of the window's own audio mixed back in.
        Asked only of a Listener that separates."""
        ...


class Listening:
    """A Listener that hears through `models`, each Phone with a Diarizer stream of its own.

    The speech model hears each window transcribed whole, never padded, and its guesses at each moment are spread
    evenly over the window, each spelling once at its likeliest token's score. The Diarizer hears each Phone's audio
    once, in its streaming steps, every Phone's next step in one go, and says who talked in each of its frames once it
    has heard the step; so a Phone's last stretch shorter than a step, and what a step hears ahead, is never diarized,
    as the Listener isn't told when a Phone's Recording ends. Each of a Phone's frames is placed on the session's clock
    by the window whose owed audio held it. A step gives a turn for each stretch of its frames in which a speaker
    talks, so talking that runs on is one turn per step. The voiceprint model hears each turn alone, over its speaker's
    talking without a break up to the turn's end, as far back as the turn's window holds, and at least
    SHORTEST_VOICEPRINT samples, reaching back before the turn where that is shorter, or past its end when it ends
    nearer than that to the Phone's first sample.
    """

    def __init__(self, models: Models, separating: bool) -> None:
        self._models = models
        self.builds = models.builds
        self._streams: dict[str, _DiarizerStream] = {}
        self._separating = separating
        # Each Phone's Diarizer chances over its latest window, which separating gates on.
        self._chances: dict[str, list[DiarizerChances]] = {}

    async def hear(self, windows: Sequence[Window]) -> Trip:
        return await self._models.trip(windows, lambda: self._heard(windows))

    def _heard(self, windows: Sequence[Window]) -> list[Heard]:
        guesses = self._guesses(windows)
        talks, chances = self._talks(windows)
        turns = self._with_voiceprints(windows, talks)
        separated = self._separated(windows, chances) if self._separating else [()] * len(windows)
        return [
            Heard(window.phone, guessed, turned, chanced, apart)
            for window, guessed, turned, chanced, apart in zip(windows, guesses, turns, chances, separated, strict=True)
        ]

    def _separated(
        self, windows: Sequence[Window], chances: Sequence[tuple[DiarizerChances, ...]]
    ) -> list[tuple[Separated, ...]]:
        """Each window's two voices, for a transcribed window in which its Phone's Diarizer, as far as it has heard,
        has two or more speakers talking at once (spec #531): each voice the speaker whose talking its loudness follows
        more closely of the two who talk most then, its words heard from the first such frame to the last, or to the
        window's end when two still talk at the last frame heard. None for any other window."""
        at_once: list[tuple[int, _AtOnce]] = []
        for number, (window, chanced) in enumerate(zip(windows, chances, strict=True)):
            heard = self._chances.setdefault(window.phone, [])
            heard[:] = [kept for kept in [*heard, *chanced] if kept.end > window.starts_at]
            if window.transcribed and (found := _two_at_once(window, heard, self._models.streaming)) is not None:
                at_once.append((number, found))
        voices = self._models.separate([windows[number] for number, _ in at_once])
        apart: list[tuple[Window, int]] = []
        for (number, found), pair in zip(at_once, voices, strict=True):
            window = windows[number]
            for voice, speaker in zip(pair, found.speakers_of(pair, window), strict=True):
                apart.append((replace(window, samples=voice), speaker))
        guesses = iter(self._guesses([voice for voice, _ in apart]))
        separated: list[tuple[Separated, ...]] = [() for _ in windows]
        for number, found in at_once:
            separated[number] = tuple(
                Separated(speaker, found.start, found.end, next(guesses)) for _, speaker in apart[:2]
            )
            apart = apart[2:]
        return separated

    def _guesses(self, windows: Sequence[Window]) -> list[tuple[Guesses, ...]]:
        transcribed = [window for window in windows if window.transcribed]
        moments = iter(self._models.transcribe(transcribed))
        guesses: list[tuple[Guesses, ...]] = []
        for window in windows:
            ranked = next(moments) if window.transcribed else ()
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
        """Each window's Diarizer turns before their voiceprints, and the chances they came from, every Phone's steps
        taken in order and each Phone's next step heard together with the other Phones' next steps."""
        steps_of_window: list[list[_Step]] = []
        steps_of_phone: dict[str, list[_Step]] = {}
        for window in windows:
            stream = self._streams.setdefault(window.phone, _DiarizerStream(window.phone, self._models.streaming))
            steps = stream.steps(window)
            steps_of_window.append(steps)
            steps_of_phone.setdefault(window.phone, []).extend(steps)
        rounds = max((len(steps) for steps in steps_of_phone.values()), default=0)
        for round_number in range(rounds):
            together = [steps[round_number] for steps in steps_of_phone.values() if round_number < len(steps)]
            for step, chances in zip(together, self._models.diarize([step.heard for step in together]), strict=True):
                step.chances = chances
        talks = [[talk for step in steps for talk in step.talks()] for steps in steps_of_window]
        kept = [tuple(step.kept() for step in steps) for steps in steps_of_window]
        for stream in self._streams.values():
            stream.forget_heard()
        return talks, kept

    def _with_voiceprints(
        self, windows: Sequence[Window], talks: Sequence[Sequence["_Talk"]]
    ) -> list[tuple[SpeakerTurn, ...]]:
        """Each window's `talks` as turns, each with the voiceprint of its stretch of the window's audio."""
        stretches = []
        for window, talked in zip(windows, talks, strict=True):
            for talk in talked:
                end = round((talk.end - window.starts_at) * RATE)
                start = max(min(round((talk.since - window.starts_at) * RATE), end - SHORTEST_VOICEPRINT), 0)
                # Only a turn ending in a Phone's first 0.25 s reaches past its end instead; the Diarizer has heard
                # a step of the window before it gives any turn.
                end = max(end, start + SHORTEST_VOICEPRINT)
                stretches.append(
                    Stretch(window.phone, talk.speaker, window.samples[start:end], window.starts_at + start / RATE)
                )
        voiceprints = iter(self._models.voiceprints(stretches))
        return [
            tuple(SpeakerTurn(talk.speaker, talk.start, talk.end, next(voiceprints)) for talk in talked)
            for talked in talks
        ]


@dataclass(frozen=True)
class _AtOnce:
    """Where in a window its Phone's Diarizer heard two speakers at once: every frame heard within the window, by
    when each starts on the session's clock, `times`, and each speaker's chance in it, `chances`; the two speakers
    who talk most where two talk at once, `talking`; the stretch of the window whose words are heard apart; and how
    many samples a frame lasts."""

    times: torch.Tensor
    chances: torch.Tensor
    talking: tuple[int, int]
    start: float
    end: float
    frame: int

    def speakers_of(self, voices: tuple[torch.Tensor, torch.Tensor], window: Window) -> tuple[int, int]:
        """Which of the two speakers talking each of `voices`, pulled out of `window`, is: the first voice is the
        first speaker if its loudness, less the second voice's, rises where the first speaker's chance, less the
        second's, does, frame by frame; otherwise the second."""
        first = ((self.times - window.starts_at) * RATE).round().long()
        at = (first[:, None] + torch.arange(self.frame)).clamp(max=len(window.samples) - 1)
        louder = voices[0][at].square().mean(dim=1) - voices[1][at].square().mean(dim=1)
        one, other = self.talking
        follows = float((louder * (self.chances[:, one] - self.chances[:, other])).sum()) >= 0
        return (one, other) if follows else (other, one)


def _two_at_once(window: Window, heard: Sequence[DiarizerChances], streaming: Streaming) -> _AtOnce | None:
    """Where in `window` its Phone's Diarizer, whose chances so far are `heard`, stepping as `streaming` says, heard
    two or more speakers talking at once; None where it heard none."""
    ends_at = window.starts_at + len(window.samples) / RATE
    times: list[float] = []
    frames: list[tuple[float, ...]] = []
    for kept in heard:
        for number, frame in enumerate(kept.frames):
            at = kept.start + number * (kept.end - kept.start) / len(kept.frames)
            if window.starts_at <= at < ends_at:
                times.append(at)
                frames.append(frame)
    if not frames:
        return None
    chances = torch.tensor(frames)
    both = ((chances > TALKING).sum(dim=1) >= 2).nonzero()[:, 0]
    if len(both) == 0:
        return None
    one, other = chances[both].sum(dim=0).topk(2).indices.tolist()
    last = int(both[-1])
    end = ends_at if last == len(times) - 1 else times[last] + streaming.frame_samples / RATE
    return _AtOnce(
        torch.tensor(times, dtype=torch.float64),
        chances,
        (one, other),
        times[int(both[0])],
        end,
        streaming.frame_samples,
    )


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
        # The first frame of the next step, None before the first step.
        self._next_frame: int | None = None
        # Where on the session's clock each window's owed audio began: its number in the stream, and its time.
        self._anchors: list[tuple[int, float]] = []
        # For each speaker, the frame their last turn ended at, and where on the session's clock they began talking
        # without a break up to it.
        self._talking: dict[int, tuple[int, float]] = {}

    def steps(self, window: Window) -> list["_Step"]:
        """The steps the audio `window` owes the Diarizer completes, in order."""
        owed = window.samples[len(window.samples) - window.diarizer_owed :]
        self._anchors.append((self._received, window.starts_at + (len(window.samples) - len(owed)) / RATE))
        self._audio = torch.cat([self._audio, owed])
        self._received += len(owed)
        streaming = self._streaming
        steps: list[_Step] = []
        while True:
            if self._next_frame is None:
                begin, end, frame = 0, streaming.first_chunk, 0
            else:
                begin = self._chunk_start(self._next_frame)
                end, frame = begin + streaming.chunk, self._next_frame
            if end > self._received:
                return steps
            samples = self._audio[begin - self._audio_from : end - self._audio_from]
            steps.append(_Step(self, DiarizerStep(self._phone, samples, frame, self.time(frame))))
            self._next_frame = frame + streaming.frames_per_step
            forget = self._chunk_start(self._next_frame)
            self._audio = self._audio[forget - self._audio_from :]
            self._audio_from = forget

    def _chunk_start(self, frame: int) -> int:
        return frame * self._streaming.frame_samples - self._streaming.reach_back

    def time(self, frame: int) -> float:
        """Where the start of the stream's `frame` falls on the session's clock, in seconds from the session's start:
        placed by the window whose owed audio held it."""
        sample = frame * self._streaming.frame_samples
        received, at = self._anchors[bisect.bisect_right(self._anchors, sample, key=lambda anchor: anchor[0]) - 1]
        return at + (sample - received) / RATE

    def talk(self, speaker: int, first: int, last: int) -> "_Talk":
        """`speaker`'s turn from the stream's frame `first` to just before `last`, on the session's clock, with where
        they began talking without a break up to its end, carried on from a turn of theirs that ended at `first`;
        asked for each turn in the order the stream heard them."""
        began = self.time(first)
        ended_at, since = self._talking.get(speaker, (-1, began))
        since = since if ended_at == first else began
        self._talking[speaker] = (last, since)
        return _Talk(speaker, began, self.time(last), since)

    def forget_heard(self) -> None:
        """Forgets where the windows began whose audio every step yet to come starts after."""
        sample = (self._next_frame or 0) * self._streaming.frame_samples
        while len(self._anchors) > 1 and self._anchors[1][0] <= sample:
            self._anchors.pop(0)


class _Step:
    """One streaming step of a Diarizer stream, as the Diarizer hears it, and, once heard, each speaker's chance of
    talking in each of its frames."""

    def __init__(self, stream: _DiarizerStream, heard: DiarizerStep) -> None:
        self.stream = stream
        self.heard = heard
        self.chances = torch.zeros(0)

    def kept(self) -> DiarizerChances:
        """The step's chances as heard, placed on the session's clock; asked before the stream forgets the step."""
        first_frame = self.heard.first_frame
        return DiarizerChances(
            self.heard.starts_at,
            self.stream.time(first_frame + len(self.chances)),
            tuple(tuple(frame) for frame in self.chances.tolist()),
        )

    def talks(self) -> list["_Talk"]:
        """Every stretch of the step's frames in which a speaker talked, on the session's clock, with where they began
        talking without a break up to its end, within this step or carried on from the stream's steps before; asked
        once per step, each stream's steps in order."""
        talking = self.chances > TALKING
        first_frame = self.heard.first_frame
        talks = []
        for speaker in range(talking.shape[1]):
            edges = torch.diff(torch.nn.functional.pad(talking[:, speaker].int(), (1, 1))).nonzero()[:, 0].tolist()
            for start, end in zip(edges[::2], edges[1::2], strict=True):
                talks.append(self.stream.talk(speaker, first_frame + start, first_frame + end))
        return sorted(talks, key=lambda talk: (talk.start, talk.speaker))


class _Talk(NamedTuple):
    """A Diarizer turn on the session's clock before its voiceprint, and where its speaker began talking without a
    break up to its end."""

    speaker: int
    start: float
    end: float
    since: float
