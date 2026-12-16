"""The stretches of a meeting a Translation reading plays: each picked utterance from the utterance before it until its
Bubble has closed. Stretches overlapping in a meeting are played as one, and none crosses meetings."""

from collections.abc import Iterable
from dataclasses import dataclass

from voicewell.benchmark.translation.transcripts import Meeting
from voicewell.bubbles import TODAYS_BUBBLE_DIALS


@dataclass(frozen=True)
class Stretch:
    """Seconds `start_s` to `end_s` of `meeting`: every utterance begun in them is played whole, the picked
    `utterances`, by number, among them."""

    meeting: Meeting
    start_s: float
    end_s: float
    utterances: tuple[int, ...]

    @property
    def played(self) -> range:
        """The numbers of the utterances it plays, in the order begun."""
        numbers = [n for n, turn in enumerate(self.meeting.turns) if self.start_s <= turn.start_s < self.end_s]
        return range(numbers[0], numbers[-1] + 1)


def stretches(meeting: Meeting, utterances: Iterable[int]) -> tuple[Stretch, ...]:
    """The stretches playing `meeting`'s utterances numbered `utterances`, in order."""
    alone = sorted(
        (
            meeting.turns[max(0, picked - 1)].start_s,
            bubble_closed_at(meeting, picked),
            picked,
        )
        for picked in utterances
    )
    merged: list[Stretch] = []
    for start, end, picked in alone:
        if merged and start < merged[-1].end_s:
            last = merged[-1]
            merged[-1] = Stretch(meeting, last.start_s, max(last.end_s, end), (*last.utterances, picked))
        else:
            merged.append(Stretch(meeting, start, end, (picked,)))
    return tuple(merged)


def bubble_closed_at(meeting: Meeting, number: int) -> float:
    """When the Bubble holding utterance `number` closes at the latest, in seconds of the meeting: once its speaker has
    paused as long as a Bubble waits, after it and any of their utterances that follow on."""
    turns = meeting.turns
    speaker, ends = turns[number].speaker, turns[number].end_s
    for turn in turns[number + 1 :]:
        if turn.start_s - ends >= TODAYS_BUBBLE_DIALS.pause:
            break
        if turn.speaker == speaker:
            ends = max(ends, turn.end_s)
    return ends + TODAYS_BUBBLE_DIALS.pause
