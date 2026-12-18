"""What the Transcript remembers of each Phone: its Turns, each with the Voice Who said it credits it to, and when the
Diarizer heard two people at once."""

import bisect
from collections.abc import Sequence
from dataclasses import dataclass, field

from voicewell.hearing import DiarizerChances, SpeakerTurn, Voiceprint
from voicewell.settings import WordsAndLines


# Compared as itself, so a turn may name the Live line opened for its words.
@dataclass(eq=False)
class Turn:
    """One of a Phone's Turns, its parts heard at each beat joined, on the session's clock: the voiceprint of
    its latest part, and the Voice it is credited to."""

    start: float
    end: float
    voiceprint: Voiceprint
    voice: int | None = None


@dataclass
class Phone:
    """What the Transcript remembers of one Phone, for as long as the Config's `entries` say."""

    entries: WordsAndLines
    # Each Diarizer speaker's turns, joined where one follows straight on from another. The speaker tells only where
    # one turn ends and the next starts.
    turns: dict[int, list[Turn]] = field(default_factory=dict)
    # The middle of each Diarizer frame heard, on the session's clock, in order, the chance of each Diarizer speaker
    # talking in it, and whether two people talked at once in it.
    _frames: list[float] = field(default_factory=list)
    _chances: list[tuple[float, ...]] = field(default_factory=list)
    _two_at_once: list[bool] = field(default_factory=list)

    def add_chances(self, chances: Sequence[DiarizerChances]) -> None:
        """Adds the Diarizer's raw chances heard here at a beat, each step after the last."""
        for step in chances:
            if not step.frames:
                continue
            length = (step.end - step.start) / len(step.frames)
            for number, frame in enumerate(step.frames):
                self._frames.append(step.start + (number + 0.5) * length)
                self._chances.append(frame)
                self._two_at_once.append(len(frame) > 1 and sorted(frame)[-2] > self.entries.two_at_once_chance)
        if self._frames:
            forgotten = bisect.bisect_left(self._frames, self._frames[-1] - self.entries.turns_remembered_seconds)
            del self._frames[:forgotten], self._chances[:forgotten], self._two_at_once[:forgotten]

    def two_at_once(self, start: float, end: float) -> float:
        """The share of the Diarizer's frames from `start` to `end` in which two people talked at once, 0 with none."""
        first, after = bisect.bisect_left(self._frames, start), bisect.bisect_left(self._frames, end)
        return sum(self._two_at_once[first:after]) / (after - first) if after > first else 0.0

    def speaker_of(self, start: float, end: float) -> tuple[int, float | None] | None:
        """Of the Diarizer speakers with a turn remembered, the one given the highest chance from `start` to `end`, with
        it; with no chance above 0, the one last heard by then, or else first heard, with None; None with no turn."""
        heard = [speaker for speaker, joined in self.turns.items() if joined]
        if not heard:
            return None
        first, after = bisect.bisect_left(self._frames, start), bisect.bisect_right(self._frames, end)
        if over := self._chances[first:after]:
            mean = {
                speaker: sum(frame[speaker] for frame in over if speaker < len(frame)) / len(over) for speaker in heard
            }
            likeliest = max(heard, key=lambda speaker: mean[speaker])
            if mean[likeliest] > 0:
                return likeliest, mean[likeliest]
        middle = (start + end) / 2
        before = [
            (min(turn.end, middle), turn.start, speaker)
            for speaker in heard
            for turn in self.turns[speaker]
            if turn.start <= middle
        ]
        if before:
            return max(before)[2], None
        return min((turn.start, speaker) for speaker in heard for turn in self.turns[speaker])[1], None

    def turn_of(self, speaker: int, start: float, end: float) -> Turn:
        """The turn of the Diarizer speaker `speaker` nearest the stretch from `start` to `end`, one it has."""
        return min(self.turns[speaker], key=lambda turn: apart((start, end), (turn.start, turn.end)))

    def add_turns(self, turns: Sequence[SpeakerTurn]) -> list[Turn]:
        """Adds `turns`, heard here at a beat, and gives each turn whose end is now known: one
        its speaker's next turn starts after, so nothing follows on from it."""
        ended = []
        for turn in turns:
            joined = self.turns.setdefault(turn.speaker, [])
            if joined and joined[-1].end >= turn.start:
                joined[-1].end = max(joined[-1].end, turn.end)
                joined[-1].voiceprint = turn.voiceprint
            else:
                ended += joined[-1:]
                joined.append(Turn(turn.start, turn.end, turn.voiceprint))
            joined[:] = [kept for kept in joined if kept.end > turn.end - self.entries.turns_remembered_seconds]
        return ended

    def turns_between(self, start: float, end: float) -> list[Turn]:
        """The turns partly within the stretch from `start` to `end`."""
        return [turn for joined in self.turns.values() for turn in joined if turn.start < end and start < turn.end]


def apart(one: tuple[float, float], other: tuple[float, float]) -> float:
    """How far apart two stretches, each from its start to its end, lie: 0 where they meet or overlap."""
    return max(other[0] - one[1], one[0] - other[1], 0.0)
