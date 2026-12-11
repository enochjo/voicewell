"""What the Transcript remembers of each Phone: its Diarizer turns, each with how loud it was and the Temporary voice
Who said it credits it to, its Loudness, and when the Diarizer heard two people at once."""

import bisect
from collections.abc import Sequence
from dataclasses import dataclass, field

from voicewell.hearing import DiarizerChances, SpeakerTurn, Voiceprint
from voicewell.transcript.loudness import Loudness, TurnLoudness

# How long, in seconds, turns and the Diarizer's frames are remembered. Longer than any word, than a beat's
# window and than the longest line length.
REMEMBERED_SECONDS = 60.0


# The Diarizer hears two people at once in a frame where its second likeliest speaker's chance is over this, as the
# word scorer's training examples count it (research/training_examples/make.py, #699).
TWO_AT_ONCE_CHANCE = 0.5


# Compared as itself, so a turn may name the Live line opened for its words.
@dataclass(eq=False)
class Turn:
    """One of a Phone's Diarizer turns, its pieces heard at each beat joined, on the session's clock: the voiceprint of
    its latest piece, how loud it was, and the Temporary voice it is credited to."""

    start: float
    end: float
    voiceprint: Voiceprint
    loudness: TurnLoudness = field(default_factory=TurnLoudness)
    voice: int | None = None


@dataclass
class Phone:
    """What the Transcript remembers of one Phone."""

    loudness: Loudness = field(default_factory=Loudness)
    # Each Diarizer speaker's turns, joined where one follows straight on from another. The speaker tells only where
    # one turn ends and the next starts.
    turns: dict[int, list[Turn]] = field(default_factory=dict)
    # The middle of each Diarizer frame heard, on the session's clock, in order, and whether two people talked at once
    # in it.
    _frames: list[float] = field(default_factory=list)
    _two_at_once: list[bool] = field(default_factory=list)

    def add_chances(self, chances: Sequence[DiarizerChances]) -> None:
        """Adds the Diarizer's raw chances heard here at a beat, each step after the last."""
        for step in chances:
            if not step.frames:
                continue
            length = (step.end - step.start) / len(step.frames)
            for number, frame in enumerate(step.frames):
                self._frames.append(step.start + (number + 0.5) * length)
                self._two_at_once.append(len(frame) > 1 and sorted(frame)[-2] > TWO_AT_ONCE_CHANCE)
        if self._frames:
            forgotten = bisect.bisect_left(self._frames, self._frames[-1] - REMEMBERED_SECONDS)
            del self._frames[:forgotten], self._two_at_once[:forgotten]

    def two_at_once(self, start: float, end: float) -> float:
        """The share of the Diarizer's frames from `start` to `end` in which two people talked at once, 0 with none."""
        first, after = bisect.bisect_left(self._frames, start), bisect.bisect_left(self._frames, end)
        return sum(self._two_at_once[first:after]) / (after - first) if after > first else 0.0

    def add_turns(self, turns: Sequence[SpeakerTurn]) -> list[Turn]:
        """Adds `turns`, heard here at a beat, with how loud they were, and gives each turn whose end is now known: one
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
            joined[:] = [kept for kept in joined if kept.end > turn.end - REMEMBERED_SECONDS]
            others = [
                (other.start, other.end)
                for speaker, kept in self.turns.items()
                if speaker != turn.speaker
                for other in kept
            ]
            self.loudness.hear_turn(joined[-1].loudness, turn.start, turn.end, others)
        return ended

    def turns_between(self, start: float, end: float) -> list[Turn]:
        """The turns partly within the stretch from `start` to `end`."""
        return [turn for joined in self.turns.values() for turn in joined if turn.start < end and start < turn.end]
