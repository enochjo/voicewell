from array import array
from dataclasses import dataclass, replace
from typing import Self

import torch

from voicewell.session.hearing.clearness import Clearness
from voicewell.session.hearing.lining_up import seconds_late
from voicewell.session.hearing.sound import Sound
from voicewell.session.hearing.talk import OVER_WITHIN_SECONDS, PhrasesInARecording, Talk
from voicewell.session.listener import DiarizerStep, Piece, RecordingId, RememberedWhileHeld, Streaming, Stretch

type PhraseKey = tuple[RecordingId, int, int]

PHONES_APART_SECONDS = 0.6
_AROUND_A_PHRASE_SECONDS = 0.2
_KEEPS_UP_WITHIN_SECONDS = 1.5
_KEPT_SECONDS = OVER_WITHIN_SECONDS + _KEEPS_UP_WITHIN_SECONDS + PHONES_APART_SECONDS


@dataclass(frozen=True)
class Speech:
    recording: "Recording"
    talk: Talk
    since: float
    to: float
    alone: tuple[tuple[float, float], ...]
    pause: float

    @property
    def key(self) -> PhraseKey:
        return self.recording.id, self.talk.speaker, self.talk.first

    @property
    def after(self) -> PhraseKey | None:
        before = self.talk.after
        return None if before is None else (self.recording.id, before.speaker, before.first)

    @property
    def seconds(self) -> float:
        return self.to - self.since

    def later_by(self, seconds: float) -> Self:
        alone = tuple((since + seconds, to + seconds) for since, to in self.alone)
        return replace(self, since=self.since + seconds, to=self.to + seconds, alone=alone)


class Recording:
    def __init__(self, recording_id: RecordingId, rate: int, *, streaming: Streaming) -> None:
        self.id = recording_id
        self.clearness = Clearness()
        self.left = False
        self.caught_up = True
        self._streaming = streaming
        self._sound = Sound(rate)
        self._phrases = PhrasesInARecording(streaming, quietest=self._sound.quietest)
        self._next_frame = 0
        self._so_far = RememberedWhileHeld()

    def arrived(self, samples: array[int], *, at: float) -> None:
        self.clearness.hear(self._sound.add(samples, at=at))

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
        self.caught_up = self._streaming.step(self._next_frame).stop > self._sound.end
        samples = self._sound.between(step.start, end=step.stop)
        return DiarizerStep(self.id, samples, frame, self._time(frame), self._so_far)

    def ended(self, step: DiarizerStep, chances: torch.Tensor) -> list[Speech]:
        return [self._speech(talk) for talk in self._phrases.take(step.first_frame, chances)]

    def rest(self) -> list[Speech]:
        return [self._speech(talk) for talk in self._phrases.rest()]

    @property
    def open(self) -> list[Speech]:
        return [self._speech(talk) for talk in self._phrases.open]

    def loudness(self, said: Speech, *, around: float) -> torch.Tensor:
        return self._sound.loudness(said.since - around, to=said.to + around)

    def late(self, said: Speech) -> float | None:
        return seconds_late(
            said.recording.loudness(said, around=0.0), within=self.loudness(said, around=PHONES_APART_SECONDS)
        )

    def stretch(self, said: Speech) -> Stretch:
        whole = self._around(said)
        alone = tuple(whole.within(since, to=to) for since, to in said.alone)
        return Stretch(self.id, whole, alone)

    def also_heard(self, said: Speech) -> Stretch | None:
        if (late := self.late(said)) is None:
            return None
        here = said.later_by(late)
        return self.stretch(here) if self._around(here).seconds >= said.seconds else None

    def _around(self, said: Speech) -> Piece:
        was_cut = said.talk.after is not None and said.talk.after.is_cut
        before = 0.0 if was_cut else _AROUND_A_PHRASE_SECONDS
        after = 0.0 if said.talk.is_cut else _AROUND_A_PHRASE_SECONDS
        return self._sound.heard(said.since - before, to=said.to + after)

    @property
    def past(self) -> float:
        return self._time(min([self._next_frame, *(talk.first for talk in self._phrases.open)]))

    def forget_before(self, since: float) -> None:
        needed = min(self.past, self._time(self._next_frame) - _KEPT_SECONDS)
        self._sound.forget_before(needed - _AROUND_A_PHRASE_SECONDS, loudness_before=since - PHONES_APART_SECONDS)

    @property
    def _heard_until(self) -> float:
        return self._sound.time(self._sound.end)

    def _speech(self, talk: Talk) -> Speech:
        alone = tuple((self._time(first), self._time(last)) for first, last in self._phrases.alone(talk))
        pause = 0.0 if talk.after is None else self._streaming.seconds(talk.first - talk.after.last)
        return Speech(self, talk, self._time(talk.first), self._time(talk.last), alone, pause)

    def _time(self, frame: int) -> float:
        return self._sound.time(frame * self._streaming.frame_samples)
