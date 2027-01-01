from collections.abc import Sequence
from dataclasses import dataclass

import torch

from voicewell.session.hearing.phrases import Latest, Phrase, PhrasesInARecording
from voicewell.session.hearing.sound import Sound
from voicewell.session.hearing.talk import Talk
from voicewell.session.listener import Piece, Streaming

_TELLS_THE_SAME_SOUND_SECONDS = 1.5
_EDGES_DIFFER_BY_SECONDS = 0.4
_AROUND_SECONDS = 1.0


@dataclass(frozen=True)
class WhoTalked:
    first: int
    chances: torch.Tensor


@dataclass(frozen=True)
class Span:
    since: float
    to: float


@dataclass(frozen=True)
class Heard:
    whole: Piece
    alone: tuple[Piece, ...]
    around: Piece


class Talked:
    def __init__(self, sound: Sound, talk: Talk, phrases: PhrasesInARecording, *, streaming: Streaming) -> None:
        self.sound = sound
        self.ends: int | None = None
        self._talk = talk
        self._phrases = phrases
        self._streaming = streaming

    def times(self, phrase: Phrase) -> Sequence[Span]:
        alone = self._talk.alone(phrase.speaker, phrase.frames)
        return [Span(self.sound.time(each.start), self.sound.time(each.stop)) for each in (phrase.frames, *alone)]

    def heard_at(self, times: Sequence[Span], *, by: "Talked") -> Heard | None:
        whole, *alone = (range(self.sound.frame(each.since), self.sound.frame(each.to)) for each in times)
        if by is not self and (not self.sound.holds(whole) or self._is_something_else(by, during=whole)):
            return None
        beside = self._streaming.frames(_AROUND_SECONDS)
        return Heard(
            self.sound.piece(whole),
            tuple(map(self.sound.piece, alone)),
            self.sound.piece(range(max(0, whole.start - beside), whole.stop + beside)),
        )

    def without_what(self, other: "Talked", who: WhoTalked) -> WhoTalked:
        since, frames = self.sound.time(who.first), len(who.chances)
        on = other.talks_at(since, frames=frames, around=_EDGES_DIFFER_BY_SECONDS)
        last = who.first + int(on.nonzero()[-1]) + 1 if on.any() else who.first
        tells_from = min(who.first, last - self._streaming.frames(_TELLS_THE_SAME_SOUND_SECONDS))
        if not on.any() or self._is_something_else(other, during=range(tells_from, last)):
            return who
        latest = other.latest_at(Span(since, self.sound.time(last)))
        if latest is not None:
            until = self.sound.frame(other.sound.time(latest.last))
            for speaker in range(who.chances.shape[1]):
                if self._talk.talks(who.chances[on, speaker]):
                    self._phrases.goes_on_from(speaker, Latest(latest.phrase, until))
        return WhoTalked(who.first, torch.where(on[:, None], 0.0, who.chances))

    def talks_at(self, since: float, *, frames: int, around: float) -> torch.Tensor:
        first, beside = self.sound.frame(since), self._streaming.frames(around)
        on = self._talk.is_on(range(first - beside, first + frames + beside)).float()
        near: torch.Tensor = on.unfold(0, 2 * beside + 1, 1).amax(dim=1) > 0
        ends = self._talk.end if self.ends is None else min(self._talk.end, self.ends)
        near[max(0, ends - first) :] = False
        return near

    def latest_at(self, span: Span) -> Latest | None:
        speaker = self._talk.who(range(self.sound.frame(span.since), self.sound.frame(span.to)), before=None)
        return None if speaker is None else self._phrases.latest(speaker)

    def _is_something_else(self, other: "Talked", *, during: range) -> bool:
        where = other.talks_at(self.sound.time(during.start), frames=len(during), around=0.0)
        return self.sound.differs_from(other.sound, during.start, where=where)
