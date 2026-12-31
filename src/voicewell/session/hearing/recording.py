import math
from array import array
from dataclasses import dataclass, replace
from functools import partial
from typing import Self

import torch

from voicewell.session.hearing.clearness import Clearness
from voicewell.session.hearing.lining_up import seconds_late
from voicewell.session.hearing.sound import Sound
from voicewell.session.hearing.talk import OVER_WITHIN_SECONDS, PhrasesInARecording, Talk
from voicewell.session.listener import DiarizerStep, Piece, RecordingId, RememberedWhileHeld, Streaming, Stretch

PHONES_APART_SECONDS = 0.6
_AROUND_A_PHRASE_SECONDS = 0.2
_A_CUT_IS_AS_QUIET_WITHIN_SECONDS = 0.2
_A_WORD_CUT_SHORT_SECONDS = 0.4
_KEEPS_UP_WITHIN_SECONDS = 1.5
_KEPT_SECONDS = OVER_WITHIN_SECONDS + _KEEPS_UP_WITHIN_SECONDS + PHONES_APART_SECONDS


@dataclass(frozen=True)
class PhraseKey:
    recording: RecordingId
    speaker: int
    first_frame: int
    parts_to_come: int


@dataclass(frozen=True)
class Speech:
    recording: "Recording"
    key: PhraseKey
    after: PhraseKey | None
    pause: float
    since: float
    to: float
    alone: tuple[tuple[float, float], ...]
    starts_at_a_cut: bool
    ends_at_a_cut: bool

    @property
    def seconds(self) -> float:
        return self.to - self.since

    def part(self, since: float, *, to: float, after: PhraseKey | None) -> Self:
        starts_later, ends_sooner = since > self.since, to < self.to
        if starts_later:
            since = self.recording.sound.quietest(
                max(self.since, since - _A_WORD_CUT_SHORT_SECONDS), to=since + _A_CUT_IS_AS_QUIET_WITHIN_SECONDS
            )
        if ends_sooner:
            to = self.recording.sound.quietest(
                to - _A_CUT_IS_AS_QUIET_WITHIN_SECONDS, to=min(self.to, to + _A_WORD_CUT_SHORT_SECONDS)
            )
        return replace(
            self,
            after=after if starts_later else self.after,
            pause=0.0 if starts_later else self.pause,
            since=since,
            to=to,
            alone=tuple(
                (max(first, since), min(last, to)) for first, last in self.alone if first < to and last > since
            ),
            starts_at_a_cut=starts_later or self.starts_at_a_cut,
            ends_at_a_cut=ends_sooner or self.ends_at_a_cut,
        )

    def with_parts_to_come(self, parts_to_come: int) -> Self:
        return replace(self, key=replace(self.key, parts_to_come=parts_to_come))

    def later_by(self, seconds: float) -> Self:
        alone = tuple((since + seconds, to + seconds) for since, to in self.alone)
        return replace(self, since=self.since + seconds, to=self.to + seconds, alone=alone)


class Recording:
    def __init__(self, recording_id: RecordingId, rate: int, *, streaming: Streaming) -> None:
        self.id = recording_id
        self.clearness = Clearness()
        self.caught_up = True
        self._streaming = streaming
        self.sound = Sound(rate)
        self._phrases = PhrasesInARecording(streaming, quietest=partial(_quietest_frame, self.sound, streaming))
        self._next_frame = 0
        self._silent_from: int | None = None
        self._so_far = RememberedWhileHeld()

    def arrived(self, samples: array[int], *, at: float) -> None:
        self.clearness.hear(self.sound.add(samples, at=at))

    def leave(self) -> None:
        self._silent_from = math.ceil(self.sound.end / self._streaming.frame_samples)
        self.sound.end_in_silence(self._streaming.closing_silence)

    @property
    def left(self) -> bool:
        return self._silent_from is not None

    def keeps_up(self, now: float) -> bool:
        return not self.left and now - self._heard_until < _KEEPS_UP_WITHIN_SECONDS

    def next_step(self) -> DiarizerStep | None:
        frame = self._next_frame
        step = self._streaming.step(frame)
        if step.stop > self.sound.end:
            return None
        self._next_frame += self._streaming.frames_per_step
        self.caught_up = self._streaming.step(self._next_frame).stop > self.sound.end
        samples = self.sound.between(step.start, end=step.stop)
        return DiarizerStep(self.id, samples, frame, self._time(frame), self._so_far)

    def ended(self, step: DiarizerStep, chances: torch.Tensor) -> list[Speech]:
        if self._silent_from is not None:
            chances = chances.clone()
            chances[max(0, self._silent_from - step.first_frame) :] = 0.0
        return [self._speech(talk) for talk in self._phrases.take(step.first_frame, chances)]

    @property
    def open(self) -> list[Speech]:
        return [self._speech(talk) for talk in self._phrases.open]

    def cut(self, said: Speech, *, at: float) -> list[Speech]:
        return [
            self._speech(talk)
            for talk in self._phrases.cut(said.key.speaker, at=_frame_at(self.sound, self._streaming, at))
        ]

    def late(self, said: Speech) -> float | None:
        return seconds_late(
            said.recording.sound.loudness(said.since, to=said.to),
            within=self.sound.loudness(said.since - PHONES_APART_SECONDS, to=said.to + PHONES_APART_SECONDS),
        )

    def stretch(self, said: Speech) -> Stretch:
        whole = self._around(said)
        alone = tuple(whole.within(since, to=to) for since, to in said.alone)
        return Stretch(self.id, whole, alone)

    def also_heard(self, said: Speech) -> Stretch | None:
        if (late := self.late(said)) is None:
            return None
        here = said.later_by(late)
        return self.stretch(here) if self.sound.holds(here.since, to=here.to) else None

    def _around(self, said: Speech) -> Piece:
        before = 0.0 if said.starts_at_a_cut else _AROUND_A_PHRASE_SECONDS
        after = 0.0 if said.ends_at_a_cut else _AROUND_A_PHRASE_SECONDS
        return self.sound.heard(said.since - before, to=said.to + after)

    @property
    def past(self) -> float:
        return self._time(min([self._next_frame, *(talk.first for talk in self._phrases.open)]))

    def forget_before(self, since: float, *, still_needed: float) -> None:
        needed = min(self.past, still_needed, self._time(self._next_frame) - _KEPT_SECONDS)
        self.sound.forget_before(needed - _AROUND_A_PHRASE_SECONDS, loudness_before=since - PHONES_APART_SECONDS)

    @property
    def _heard_until(self) -> float:
        return self.sound.time(self.sound.end)

    def _speech(self, talk: Talk) -> Speech:
        alone = tuple((self._time(first), self._time(last)) for first, last in self._phrases.alone(talk))
        pause = 0.0 if talk.after is None else self._streaming.seconds(talk.first - talk.after.last)
        return Speech(
            self,
            self._key(talk),
            None if talk.after is None else self._key(talk.after),
            pause,
            self._time(talk.first),
            self._time(talk.last),
            alone,
            starts_at_a_cut=talk.after is not None and talk.after.is_cut,
            ends_at_a_cut=talk.is_cut,
        )

    def _key(self, talk: Talk) -> PhraseKey:
        return PhraseKey(self.id, talk.speaker, talk.first, parts_to_come=0)

    def _time(self, frame: int) -> float:
        return _time_of(self.sound, self._streaming, frame)


def _quietest_frame(sound: Sound, streaming: Streaming, first: int, *, last: int) -> int:
    quietest = sound.quietest(_time_of(sound, streaming, first), to=_time_of(sound, streaming, last))
    return _frame_at(sound, streaming, quietest)


def _time_of(sound: Sound, streaming: Streaming, frame: int) -> float:
    return sound.time(frame * streaming.frame_samples)


def _frame_at(sound: Sound, streaming: Streaming, time: float) -> int:
    return sound.place(time) // streaming.frame_samples
