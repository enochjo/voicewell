import itertools
from collections.abc import Iterable, Sequence
from dataclasses import replace

from voicewell.session.config import TurnEntries
from voicewell.session.hearing.listener import RATE, Stretch
from voicewell.session.hearing.recording import Recording, Speech

_MOST_RECORDINGS = 3


class TurnsThatCount:
    def __init__(self, entries: TurnEntries) -> None:
        self._entries = entries
        self._counted: dict[int, Speech] = {}

    def __contains__(self, turn: int) -> bool:
        return turn in self._counted

    def count(self, turn: int, said: Speech, *, still_heard: Sequence[Speech]) -> bool:
        counts = self.would_count(turn, said, still_heard=still_heard)
        if counts:
            self._counted[turn] = said
        return counts

    def would_count(self, turn: int, said: Speech, *, still_heard: Sequence[Speech]) -> bool:
        return turn in self._counted or not self._already_heard(said, still_heard)

    def forget_before(self, since: float) -> None:
        self._counted = {turn: said for turn, said in self._counted.items() if said.to >= since}

    def _already_heard(self, said: Speech, still_heard: Sequence[Speech]) -> bool:
        apart = self._entries.phones_apart_seconds
        around = replace(said, since=said.since - apart, to=said.to + apart)
        near: dict[Recording, list[Speech]] = {}
        for other in (*self._counted.values(), *still_heard):
            if other.recording is not said.recording and _shared(other, around):
                near.setdefault(other.recording, []).append(other)
        heard = sum(_seconds_heard(said, recording, turns) for recording, turns in near.items())
        return heard > self._entries.heard_already * said.seconds


def _seconds_heard(said: Speech, recording: Recording, turns: Sequence[Speech]) -> float:
    if (late := recording.late(said)) is not None:
        return sum(_shared(said.later_by(late), turn) for turn in turns)
    return sum(_shared(said, one, other) for one, other in itertools.combinations(turns, 2))


def _shared(*said: Speech) -> float:
    return max(0.0, min(each.to for each in said) - max(each.since for each in said))


def through_the_clearest(turn: int, said: Speech, recordings: Iterable[Recording]) -> tuple[Stretch, ...]:
    heard = {said.recording: said.recording.stretch(said, turn)}
    for recording in recordings:
        if recording is not said.recording and (late := recording.late(said)) is not None:
            stretch = recording.stretch(said.later_by(late), turn)
            if len(stretch.samples) >= said.seconds * RATE:
                heard[recording] = stretch
    clearest_last = sorted(heard, key=lambda recording: recording.clearness.of(heard[recording].samples_alone))
    return tuple(heard[recording] for recording in clearest_last[-_MOST_RECORDINGS:])
