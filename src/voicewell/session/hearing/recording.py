from array import array
from collections.abc import Callable

import torch

from voicewell.session.hearing.clearness import Clearness
from voicewell.session.hearing.phrases import News
from voicewell.session.hearing.sound import Sound
from voicewell.session.hearing.speech import Speech
from voicewell.session.hearing.talked import WhoTalked
from voicewell.session.ids import PhraseId
from voicewell.session.listener import DiarizerStep, RecordingId, RememberedWhileHeld, Streaming

_KEEPS_UP_WITHIN_SECONDS = 1.5


class Recording:
    def __init__(
        self, recording_id: RecordingId, rate: int, *, streaming: Streaming, new: Callable[[], PhraseId]
    ) -> None:
        self.id = recording_id
        self.clearness = Clearness()
        self.to_take = list[WhoTalked]()
        self._streaming = streaming
        self._sound = Sound(rate, streaming)
        self.speech = Speech(self._sound, streaming, new=new)
        self._next_frame = 0
        self._so_far = RememberedWhileHeld()

    def arrived(self, samples: array[int], *, at: float) -> None:
        self.clearness.hear(self._sound.add(samples, at=at))

    def leave(self) -> None:
        self.speech.talked.ends = self._sound.end_in_silence()

    @property
    def left(self) -> bool:
        return self.speech.talked.ends is not None

    def keeps_up(self, now: float) -> bool:
        return not self.left and now - self._sound.arrived_until < _KEEPS_UP_WITHIN_SECONDS

    @property
    def is_behind(self) -> bool:
        return self._sound.step(self._next_frame) is not None

    def next_step(self) -> DiarizerStep | None:
        frame = self._next_frame
        step = self._sound.step(frame)
        if step is None:
            return None
        self._next_frame += self._streaming.frames_per_step
        return DiarizerStep(self.id, step.samples, frame, step.starts_at, self._so_far)

    def heard(self, step: DiarizerStep, chances: torch.Tensor) -> None:
        if (ends := self.speech.talked.ends) is not None:
            chances = chances.clone()
            chances[max(0, ends - step.first_frame) :] = 0.0
        self.to_take.append(WhoTalked(step.first_frame, chances))

    def stops(self) -> News:
        stopped = self.speech.stops()
        if len(stopped.given_back.chances):
            self.to_take.insert(0, stopped.given_back)
        return stopped.news

    def time_of(self, who: WhoTalked) -> float:
        return self._sound.time(who.first + len(who.chances))

    @property
    def is_heard_out(self) -> bool:
        is_taken = self.speech.talk.end >= self._next_frame and not self.is_behind
        return self.left and is_taken and self.speech.words_wanted(can_wait=False) is None and not self.speech.goes_on

    def forget_before(self, since: float) -> None:
        self.speech.forget_before(since, still_to_hear=min(self.speech.talk.end, self._next_frame))
