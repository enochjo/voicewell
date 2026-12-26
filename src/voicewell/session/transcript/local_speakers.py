import bisect
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from voicewell.session.hearing import SHORTEST_VOICEPRINT_SECONDS, Heard, SpeakerTurn
from voicewell.session.transcript.voice_decision import Pooled

type Stretch = tuple[float, float]


@dataclass(frozen=True)
class EndedTurn:
    stretch: Stretch
    pooled: Pooled


@dataclass(frozen=True)
class LikeliestSpeaker:
    local: "LocalSpeaker"
    chance: float | None


class LocalSpeaker:
    def __init__(self, phone: str, speaker: int, remembered_seconds: float, *, watched: bool) -> None:
        self.phone = phone
        self.speaker = speaker
        self.voice: int | None = None
        self._remembered_seconds = remembered_seconds
        self._watched = watched
        self._stretches: list[Stretch] = []
        self._ended: list[EndedTurn] = []
        self._latest: Pooled | None = None
        self._before: Pooled | None = None

    @property
    def stretches(self) -> Sequence[Stretch]:
        return self._stretches

    @property
    def ended(self) -> Sequence[EndedTurn]:
        return self._ended

    @property
    def pooled(self) -> Pooled:
        assert self._latest is not None, "a Local speaker is known by its first Turn"
        if self._before is None:
            return self._latest
        return Pooled(self._before.summed + self._latest.summed, self._before.seconds + self._latest.seconds)

    @property
    def remembered(self) -> Sequence[Stretch]:
        since = self._stretches[-1][1] - self._remembered_seconds
        return self._stretches[bisect.bisect_right(self._stretches, since, key=lambda turn: turn[1]) :]

    def hear(self, part: SpeakerTurn) -> Stretch | None:
        ended = None
        if self._stretches and self._stretches[-1][1] >= part.start:
            start, end = self._stretches[-1]
            self._stretches[-1] = (start, max(end, part.end))
        else:
            if self._latest is not None:
                ended = self._stretches[-1]
                if self._watched:
                    self._ended.append(EndedTurn(ended, self._latest))
                self._before = self.pooled
            self._stretches.append((part.start, part.end))
        start, end = self._stretches[-1]
        seconds = max(end - start, SHORTEST_VOICEPRINT_SECONDS)
        values = np.array(part.voiceprint.values, dtype=np.float64)
        self._latest = Pooled(values / float(np.linalg.norm(values)) * seconds, seconds)
        return ended


class Phone:
    def __init__(self, name: str, remembered_seconds: float, *, watched: bool) -> None:
        self._name = name
        self._remembered_seconds = remembered_seconds
        self._watched = watched
        self.speakers: dict[int, LocalSpeaker] = {}
        self._frames: list[float] = []
        self._chances: list[tuple[float, ...]] = []

    def hear(self, heard: Heard) -> list[tuple[LocalSpeaker, Stretch | None]]:
        for step in heard.chances:
            length = (step.end - step.start) / len(step.frames)
            self._frames += [step.start + (number + 0.5) * length for number in range(len(step.frames))]
            self._chances += step.frames
        if self._frames:
            forgotten = bisect.bisect_left(self._frames, self._frames[-1] - self._remembered_seconds)
            del self._frames[:forgotten], self._chances[:forgotten]
        talked = []
        for part in heard.turns:
            if part.speaker not in self.speakers:
                self.speakers[part.speaker] = LocalSpeaker(
                    self._name, part.speaker, self._remembered_seconds, watched=self._watched
                )
            local = self.speakers[part.speaker]
            talked.append((local, local.hear(part)))
        return talked

    def speaker_of(self, start: float, *, end: float) -> LikeliestSpeaker | None:
        if not self.speakers:
            return None
        first, after = bisect.bisect_left(self._frames, start), bisect.bisect_right(self._frames, end)
        if over := self._chances[first:after]:
            mean = {speaker: sum(frame[speaker] for frame in over) / len(over) for speaker in self.speakers}
            likeliest = max(mean, key=mean.__getitem__)
            if mean[likeliest] > 0:
                return LikeliestSpeaker(self.speakers[likeliest], mean[likeliest])
        middle = (start + end) / 2
        turns = [(turn, speaker) for speaker, local in self.speakers.items() for turn in local.remembered]
        if before := [(min(to, middle), since, speaker) for (since, to), speaker in turns if since <= middle]:
            return LikeliestSpeaker(self.speakers[max(before)[2]], None)
        return LikeliestSpeaker(self.speakers[min((since, speaker) for (since, _), speaker in turns)[1]], None)

    def talking(self, start: float, *, end: float) -> list[tuple[LocalSpeaker, float]]:
        return [
            (local, max(since, start))
            for local in self.speakers.values()
            for since, to in local.remembered
            if since < end and start < to
        ]
