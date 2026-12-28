from array import array
from dataclasses import dataclass, replace
from typing import Self

import torch

from voicewell.session.config import TurnEntries
from voicewell.session.hearing.ear import Clearness
from voicewell.session.hearing.lining_up import Loudness, line_up
from voicewell.session.hearing.listener import DiarizerStep, Piece, Streaming, Stretch
from voicewell.session.hearing.sound import Sound
from voicewell.session.hearing.turns import Talk, TurnsInARecording

_AROUND_A_TURN_SECONDS = 0.2
_KEEPS_UP_WITHIN_SECONDS = 1.5
_TELLS_A_VOICE_SECONDS = 0.4


@dataclass(frozen=True)
class Speech:
    recording: "Recording"
    begun: Talk
    since: float
    to: float
    alone: tuple[tuple[float, float], ...]

    @property
    def seconds(self) -> float:
        return self.to - self.since

    @property
    def seconds_alone(self) -> float:
        return sum(to - since for since, to in self.alone)

    def later_by(self, seconds: float) -> Self:
        alone = tuple((since + seconds, to + seconds) for since, to in self.alone)
        return replace(self, since=self.since + seconds, to=self.to + seconds, alone=alone)


class Recording:
    def __init__(self, name: str, rate: int, entries: TurnEntries, *, streaming: Streaming, starts_at: float) -> None:
        self.name = name
        self.clearness = Clearness()
        self.left = False
        self._entries = entries
        self._streaming = streaming
        self._sound = Sound(rate, starts_at=starts_at)
        self._loudness = Loudness()
        self._turns = TurnsInARecording(entries, streaming)
        self._kept_seconds = (
            entries.longest_seconds
            + max(entries.pause_seconds, entries.pause_seconds_when_long)
            + _KEEPS_UP_WITHIN_SECONDS
            + entries.phones_apart_seconds
        )
        self._next_frame = 0

    def arrived(self, samples: array[int], *, at: float) -> None:
        before = self._sound.end
        self._sound.add(samples, at=at)
        new = self._sound.between(before, end=self._sound.end)
        self.clearness.hear(new)
        self._loudness.hear(new)

    def leave(self) -> None:
        self._sound.end_in_silence(self._streaming.closing_silence)
        self.left = True

    def keeps_up(self, now: float) -> bool:
        return now - self._heard_until < _KEEPS_UP_WITHIN_SECONDS

    def next_step(self) -> DiarizerStep | None:
        frame = self._next_frame
        step = self._streaming.step(frame)
        if step.stop > self._sound.end:
            return None
        self._next_frame += self._streaming.frames_per_step
        return DiarizerStep(self.name, self._sound.between(step.start, end=step.stop), frame, self._time(frame))

    def ended(self, step: DiarizerStep, chances: torch.Tensor) -> list[Speech]:
        return [self._speech(talk) for talk in self._turns.take(step.first_frame, chances)]

    def rest(self) -> list[Speech]:
        return [self._speech(talk) for talk in self._turns.rest()]

    @property
    def open(self) -> list[Speech]:
        return [self._speech(talk) for talk in self._turns.open]

    def loudness(self, said: Speech, *, around: float) -> torch.Tensor:
        start, end = self._sound.place(said.since - around), self._sound.place(said.to + around)
        return self._loudness.between(start, end=end)

    def late(self, said: Speech) -> float | None:
        apart = self._entries.phones_apart_seconds
        lined_up = line_up(said.recording.loudness(said, around=0.0), within=self.loudness(said, around=apart))
        return lined_up.seconds_late if lined_up.likeness >= self._entries.same_speech else None

    def stretch(self, said: Speech, turn: int) -> Stretch:
        return self._stretch(said, turn, self._around(said))

    def also_heard(self, said: Speech, turn: int) -> Stretch | None:
        if (late := self.late(said)) is None:
            return None
        here = said.later_by(late)
        whole = self._around(here)
        return self._stretch(here, turn, whole) if whole.seconds >= said.seconds else None

    def _around(self, said: Speech) -> Piece:
        return self._sound.heard(said.since - _AROUND_A_TURN_SECONDS, to=said.to + _AROUND_A_TURN_SECONDS)

    def _stretch(self, said: Speech, turn: int, whole: Piece) -> Stretch:
        alone = tuple(whole.within(since, to=to) for since, to in said.alone)
        tells = sum(piece.seconds for piece in alone) >= _TELLS_A_VOICE_SECONDS
        return Stretch(turn, self.name, whole, alone if tells else (whole,))

    @property
    def past(self) -> float:
        return self._time(min([self._next_frame, *(talk.first for talk in self._turns.unfinished)]))

    def forget_before(self, since: float) -> None:
        self._loudness.forget_before(self._sound.place(since))
        needed = min(self.past, self._heard_until - self._kept_seconds)
        self._sound.forget_before(self._sound.place(needed - _AROUND_A_TURN_SECONDS))

    @property
    def _heard_until(self) -> float:
        return self._sound.time(self._sound.end)

    def _speech(self, talk: Talk) -> Speech:
        alone = tuple((self._time(part.first), self._time(part.last)) for part in self._turns.alone(talk))
        return Speech(self, replace(talk, last=talk.first), self._time(talk.first), self._time(talk.last), alone)

    def _time(self, frame: int) -> float:
        return self._sound.time(frame * self._streaming.frame_samples)
