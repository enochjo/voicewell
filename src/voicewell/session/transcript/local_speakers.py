"""Local speakers: each person the Diarizer tells apart on one Phone, for its whole Recording, with all their speech
pooled, whether or not a word was shown in it, so Who said it never hangs on the word scorer's choices."""

import bisect
from dataclasses import dataclass, field

import numpy as np

from voicewell.session.hearing import SHORTEST_VOICEPRINT_SECONDS, Heard, SpeakerTurn
from voicewell.session.transcript.voice_decision import Pooled

# A Turn's start and end on the session's clock.
type Stretch = tuple[float, float]


# Compared as itself, so what is known of one can be kept by it.
@dataclass(eq=False)
class LocalSpeaker:
    """One Local speaker: its Phone, by name, and its Diarizer speaker there; the Voice it is in, None only until the
    Voice decision is first asked, at the beat it is first heard; and, only if `watched`, each of its Turns that ended,
    with its speech pooled alone."""

    phone: str
    speaker: int
    remembered_seconds: float
    watched: bool
    voice: int | None = None
    # Every Turn, its parts heard at each beat joined, in order, the latest still growing.
    stretches: list[Stretch] = field(default_factory=list)
    ended: list[tuple[Stretch, Pooled]] = field(default_factory=list)
    # The latest Turn's speech, by the voiceprint of its latest part, and that of every Turn before it.
    _latest: Pooled | None = None
    _before: Pooled | None = None

    @property
    def pooled(self) -> Pooled:
        """Its speech so far, each Turn weighed by its length, at least the shortest voiceprint's."""
        assert self._latest is not None, "a Local speaker is known by its first Turn"
        if self._before is None:
            return self._latest
        return Pooled(self._before.summed + self._latest.summed, self._before.seconds + self._latest.seconds)

    @property
    def remembered(self) -> list[Stretch]:
        """Its Turns ended within the Config's remembered seconds of its latest's end."""
        since = self.stretches[-1][1] - self.remembered_seconds
        return self.stretches[bisect.bisect_right(self.stretches, since, key=lambda turn: turn[1]) :]

    def hear(self, part: SpeakerTurn) -> Stretch | None:
        """Hears `part`, a new Turn unless it follows straight on from the latest, which it then ends and gives."""
        ended = None
        if self.stretches and self.stretches[-1][1] >= part.start:
            start, end = self.stretches[-1]
            self.stretches[-1] = (start, max(end, part.end))
        else:
            if self._latest is not None:
                ended = self.stretches[-1]
                if self.watched:
                    self.ended.append((ended, self._latest))
                self._before = self.pooled
            self.stretches.append((part.start, part.end))
        start, end = self.stretches[-1]
        seconds = max(end - start, SHORTEST_VOICEPRINT_SECONDS)
        values = np.array(part.voiceprint.values, dtype=np.float64)
        self._latest = Pooled(values / float(np.linalg.norm(values)) * seconds, seconds)
        return ended


class Phone:
    """What the Transcript remembers of the Phone named `name`: its Local speakers, `watched` or not, and the Diarizer's
    chances, for the Config's remembered seconds."""

    def __init__(self, name: str, remembered_seconds: float, watched: bool) -> None:
        self._name = name
        self._remembered_seconds = remembered_seconds
        self._watched = watched
        # Its Local speakers, by Diarizer speaker, in the order first heard.
        self.speakers: dict[int, LocalSpeaker] = {}
        # The middle of each Diarizer frame heard, on the session's clock, in order, and the chance of each Diarizer
        # speaker talking in it.
        self._frames: list[float] = []
        self._chances: list[tuple[float, ...]] = []

    def hear(self, heard: Heard) -> list[tuple[LocalSpeaker, Stretch | None]]:
        """Hears what was heard here at a beat, and gives the Local speaker of each part of a Turn, in order, with its
        Turn before if the part shows that one ended."""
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
                    self._name, part.speaker, self._remembered_seconds, self._watched
                )
            local = self.speakers[part.speaker]
            talked.append((local, local.hear(part)))
        return talked

    def speaker_of(self, start: float, end: float) -> tuple[LocalSpeaker, float | None] | None:
        """The Local speaker given the highest mean chance from `start` to `end`, with it; with no chance above 0, the
        one last heard by then, or else first heard, with None; None with nobody heard here yet."""
        if not self.speakers:
            return None
        first, after = bisect.bisect_left(self._frames, start), bisect.bisect_right(self._frames, end)
        if over := self._chances[first:after]:
            mean = {speaker: sum(frame[speaker] for frame in over) / len(over) for speaker in self.speakers}
            likeliest = max(mean, key=mean.__getitem__)
            if mean[likeliest] > 0:
                return self.speakers[likeliest], mean[likeliest]
        middle = (start + end) / 2
        turns = [(turn, speaker) for speaker, local in self.speakers.items() for turn in local.remembered]
        if before := [(min(to, middle), since, speaker) for (since, to), speaker in turns if since <= middle]:
            return self.speakers[max(before)[2]], None
        return self.speakers[min((since, speaker) for (since, _), speaker in turns)[1]], None

    def talking(self, start: float, end: float) -> list[tuple[LocalSpeaker, float]]:
        """The Local speaker of each Turn partly within `start` to `end`, with when in it they are first heard."""
        return [
            (local, max(since, start))
            for local in self.speakers.values()
            for since, to in local.remembered
            if since < end and start < to
        ]
