"""The stretches of a meeting a Translation reading plays: each picked Moment with the talk before it, so the
translator remembers what it would live, and after it, until the Moment's Bubble has closed. Stretches near each other
in a meeting are played as one, and none crosses meetings."""

from collections.abc import Iterable
from dataclasses import dataclass

from voicewell.bench.translation.transcripts import Meeting
from voicewell.bubbles import TODAYS_BUBBLE_DIALS

# Talk played before a Moment, so the translator has the memory it would have live: the 120 s it is sent of the meeting.
_LEAD_IN_SECONDS = 120.0
# Talk played after a Moment's last word at least, so the Judge sees all a reader would. Guessed.
_TAIL_SECONDS = 15.0
# Stretches of one meeting closer than this are played straight through as one. Guessed.
_MERGED_UNDER_SECONDS = 30.0


@dataclass(frozen=True)
class Stretch:
    """Seconds `start_s` to `end_s` of `meeting`: every turn begun in them is played whole, the `moments`, by
    number, among them."""

    meeting: Meeting
    start_s: float
    end_s: float
    moments: tuple[int, ...]

    @property
    def played(self) -> range:
        """The numbers of the turns it plays, in the order begun."""
        numbers = [n for n, turn in enumerate(self.meeting.turns) if self.start_s <= turn.start_s < self.end_s]
        return range(numbers[0], numbers[-1] + 1)


def stretches(meeting: Meeting, moments: Iterable[int]) -> tuple[Stretch, ...]:
    """The stretches playing `meeting`'s turns numbered `moments`, in order."""
    alone = sorted(
        (
            max(0.0, meeting.turns[moment].start_s - _LEAD_IN_SECONDS),
            max(meeting.turns[moment].end_s + _TAIL_SECONDS, bubble_closed_at(meeting, moment)),
            moment,
        )
        for moment in moments
    )
    merged: list[Stretch] = []
    for start, end, moment in alone:
        if merged and start - merged[-1].end_s < _MERGED_UNDER_SECONDS:
            last = merged[-1]
            merged[-1] = Stretch(meeting, last.start_s, max(last.end_s, end), (*last.moments, moment))
        else:
            merged.append(Stretch(meeting, start, end, (moment,)))
    return tuple(merged)


def bubble_closed_at(meeting: Meeting, number: int) -> float:
    """When the Bubble holding turn `number` closes at the latest, in seconds of the meeting: once its speaker has
    paused as long as a Bubble waits, after it and any of their turns that follow on."""
    turns = meeting.turns
    speaker, ends = turns[number].speaker, turns[number].end_s
    for turn in turns[number + 1 :]:
        if turn.start_s - ends >= TODAYS_BUBBLE_DIALS.pause:
            break
        if turn.speaker == speaker:
            ends = max(ends, turn.end_s)
    return ends + TODAYS_BUBBLE_DIALS.pause
