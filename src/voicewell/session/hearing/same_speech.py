import itertools
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from voicewell.session.hearing.listener import EndedTurn
from voicewell.session.hearing.recording import PHONES_APART_SECONDS, Recording, Speech, TurnKey

_HEARD_ALREADY = 0.2
_MOST_RECORDINGS = 3


@dataclass(frozen=True)
class _GaveWay:
    said: Speech
    to: frozenset[TurnKey]


class TurnsThatCount:
    def __init__(self) -> None:
        self._counted: dict[TurnKey, Speech] = {}
        self._gave_way: dict[TurnKey, _GaveWay] = {}

    def __contains__(self, said: Speech) -> bool:
        return said.turn in self._counted

    def count(self, said: Speech, *, still_heard: Sequence[Speech]) -> bool:
        counts = self.would_count(said, still_heard=still_heard)
        self._gave_way.pop(said.turn, None)
        if counts:
            self._counted[said.turn] = said
            self._gave_way = {turn: each for turn, each in self._gave_way.items() if said.turn not in each.to}
        elif not self._already_heard(said, ()):
            self._gave_way[said.turn] = _GaveWay(said, frozenset(other.turn for other in still_heard))
        return counts

    def gave_way_to_none_of(self, still_open: Iterable[Speech]) -> list[Speech]:
        turns = {said.turn for said in still_open}
        return [each.said for each in self._gave_way.values() if turns.isdisjoint(each.to)]

    def would_count(self, said: Speech, *, still_heard: Sequence[Speech]) -> bool:
        return said in self or not self._already_heard(said, still_heard)

    def forget_before(self, since: float) -> None:
        self._counted = {turn: said for turn, said in self._counted.items() if said.to >= since - PHONES_APART_SECONDS}

    def _already_heard(self, said: Speech, still_heard: Sequence[Speech]) -> bool:
        around = replace(said, since=said.since - PHONES_APART_SECONDS, to=said.to + PHONES_APART_SECONDS)
        near: dict[Recording, list[Speech]] = {}
        for other in (*self._counted.values(), *still_heard):
            if other.recording is not said.recording and _shared(other, around):
                near.setdefault(other.recording, []).append(other)
        heard = sum(_seconds_heard(said, recording, turns) for recording, turns in near.items())
        return heard > _HEARD_ALREADY * said.seconds


def _seconds_heard(said: Speech, recording: Recording, turns: Sequence[Speech]) -> float:
    if (late := recording.late(said)) is not None:
        return sum(_shared(said.later_by(late), turn) for turn in turns)
    return sum(_shared(said, one, other) for one, other in itertools.combinations(turns, 2))


def _shared(*said: Speech) -> float:
    return max(0.0, min(each.to for each in said) - max(each.since for each in said))


def through_the_clearest(turn: int, said: Speech, recordings: Iterable[Recording]) -> EndedTurn:
    heard = {said.recording: said.recording.stretch(said)}
    for recording in recordings:
        if recording is not said.recording and (stretch := recording.also_heard(said)) is not None:
            heard[recording] = stretch
    clearest_last = sorted(heard, key=lambda recording: recording.clearness.of(heard[recording].samples_alone))
    *others, clearest = (heard[recording] for recording in clearest_last[-_MOST_RECORDINGS:])
    return EndedTurn(turn, clearest, tuple(others))
