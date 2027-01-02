import itertools
import math
from array import array
from collections import deque
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from functools import partial
from typing import Protocol

import torch

from voicewell.session.hearing.recording import PHONES_APART_SECONDS, PhraseKey, Recording, Speech
from voicewell.session.hearing.talk import SHORTEST_SECONDS
from voicewell.session.ids import PhraseId
from voicewell.session.listener import DiarizerStep, Heard, HeardAs, HeardLive, RecordingId, Streaming, Stretch

_HEARD_ALREADY = 0.2
_WORTH_HEARING_SECONDS = 0.4
_MOST_RECORDINGS = 3
_SHOWN_AFTER_SECONDS = 0.8


@dataclass(frozen=True)
class CarriesOn:
    after: PhraseId
    pause: float


@dataclass(frozen=True)
class LivePhrase:
    id: PhraseId
    carries_on: CarriesOn | None
    seconds_alone: float
    heard: HeardLive


@dataclass(frozen=True)
class SaidPhrase:
    id: PhraseId
    carries_on: CarriesOn | None
    seconds_alone: float
    hearings: Sequence[HeardAs]
    voiceprint: tuple[float, ...]
    start: datetime
    end: datetime


@dataclass(frozen=True)
class SettledPhrase:
    said: SaidPhrase
    judge: Heard


@dataclass(frozen=True)
class PhraseGone:
    id: PhraseId
    carried_on: CarriesOn | None


class _ToldWhoTalks(Protocol):
    def __call__(self, chances: Sequence[torch.Tensor], *, now: float) -> None: ...


@dataclass(frozen=True)
class WhoTalks:
    steps: Sequence[DiarizerStep]
    then: _ToldWhoTalks


@dataclass(frozen=True)
class WhatIsBeingSaid:
    talking: Mapping[PhraseId, Stretch]
    then: Callable[[Mapping[PhraseId, HeardLive]], None]


@dataclass(frozen=True)
class WhatWasSaid:
    clearest_first: Sequence[Stretch]
    then: Callable[[Heard | None], None]


type Ask = WhoTalks | WhatIsBeingSaid | WhatWasSaid


@dataclass(frozen=True)
class _Talking:
    carries_on: CarriesOn | None
    heard: Stretch


@dataclass(frozen=True)
class _Ended:
    phrase: PhraseId
    carries_on: CarriesOn | None
    clearest_first: Sequence[Stretch]


@dataclass(frozen=True)
class _Heard:
    since: float
    to: float
    by: PhraseKey


@dataclass(frozen=True)
class _News:
    parts: Sequence[Speech]
    end_heard_as: PhraseKey | None


class Recordings:
    def __init__(
        self,
        streaming: Streaming,
        *,
        began: datetime,
        take: Callable[[LivePhrase | SettledPhrase | PhraseGone], None],
        is_shown: Callable[[PhraseId], bool],
    ) -> None:
        self._streaming = streaming
        self._began = began
        self._take = take
        self._is_shown = is_shown
        self._going: dict[RecordingId, Recording] = {}
        self._ear: Recording | None = None
        self._counted: dict[PhraseKey, Speech] = {}
        self._waiting: dict[PhraseKey, Speech] = {}
        self._heard_as: dict[PhraseKey, PhraseKey] = {}
        self._numbers: dict[PhraseKey, PhraseId] = {}
        self._talking: dict[PhraseId, _Talking] = {}
        self._being_heard: dict[PhraseId, _Talking] | None = None
        self._to_settle = deque[_Ended]()
        self._is_diarizing = self._is_settling = False

    @property
    def all_heard(self) -> bool:
        return not self._going and not self._to_settle

    def arrived(self, recording: RecordingId, samples: array[int], *, rate: int, at: float) -> None:
        if recording not in self._going:
            self._going[recording] = Recording(recording, rate, streaming=self._streaming)
        self._going[recording].arrived(samples, at=at)

    def leave(self, recording: RecordingId) -> None:
        if recording in self._going:
            self._going[recording].leave()

    def let_go(self) -> None:
        self._ear = None
        for held in (self._going, self._counted, self._waiting):
            held.clear()
        for talking in self._live:
            talking.clear()

    def to_ask(self) -> Sequence[Ask]:
        asks = list[Ask]()
        if not self._is_diarizing:
            steps = [step for recording in self._going.values() if (step := recording.next_step()) is not None]
            if steps:
                self._is_diarizing = True
                asks.append(WhoTalks(steps, partial(self._told_who_talks, steps)))
            else:
                self._end_what_left()
                self._forget_what_every_recording_is_past()
        if self._being_heard is None and self._talking:
            asks.append(self._next_to_hear_live())
        if not self._is_settling and self._to_settle:
            self._is_settling = True
            asks.append(self._next_to_settle())
        return asks

    def _next_to_hear_live(self) -> WhatIsBeingSaid:
        self._being_heard, self._talking = self._talking, {}
        return WhatIsBeingSaid(
            {phrase: each.heard for phrase, each in self._being_heard.items()},
            self._told_what_is_being_said,
        )

    def _next_to_settle(self) -> WhatWasSaid:
        ended = self._to_settle[0]
        return WhatWasSaid(ended.clearest_first, partial(self._told_what_was_said, ended))

    def _told_who_talks(self, steps: Sequence[DiarizerStep], chances: Sequence[torch.Tensor], *, now: float) -> None:
        self._is_diarizing = False
        self._choose_the_ear(now)
        heard = [(self._going[step.recording], step, chance) for step, chance in zip(steps, chances, strict=True)]
        for recording, step, chance in sorted(heard, key=lambda each: each[0] is not self._ear):
            for said in recording.ended(step, chance):
                self._ended(said)
        self._look_again_at_what_waits()
        ear = self._ear
        if ear is not None and ear.caught_up and any(step.recording == ear.id for step in steps):
            self._talking = self._to_show(ear)

    def _told_what_is_being_said(self, heard: Mapping[PhraseId, HeardLive]) -> None:
        assert self._being_heard is not None, "live words are told only once asked for"
        still_talking, self._being_heard = self._being_heard, None
        for phrase, each in still_talking.items():
            if phrase in heard:
                self._take(LivePhrase(phrase, each.carries_on, each.heard.seconds_alone, heard[phrase]))

    def _told_what_was_said(self, ended: _Ended, heard: Heard | None) -> None:
        self._is_settling = False
        if heard is None:
            self._over(ended.phrase, PhraseGone(ended.phrase, ended.carries_on))
        else:
            clearest = ended.clearest_first[0]
            start = self._began + timedelta(seconds=clearest.whole.starts_at)
            end = start + timedelta(seconds=clearest.whole.seconds)
            said = SaidPhrase(
                ended.phrase,
                ended.carries_on,
                clearest.seconds_alone,
                heard.hearings,
                heard.voiceprint,
                start,
                end,
            )
            self._over(ended.phrase, SettledPhrase(said, judge=heard))
        self._to_settle.popleft()

    def _to_show(self, ear: Recording) -> dict[PhraseId, _Talking]:
        news = [self._news_in(said, heard=self._counted.values()) for said in ear.open]
        numbered = [
            (self._number(each.parts[-1].key), each.parts[-1])
            for each in news
            if each.parts and each.end_heard_as is None
        ]
        return {
            phrase: _Talking(self._carries_on(said), said.recording.stretch(said))
            for phrase, said in numbered
            if said.seconds >= (_SHOWN_AFTER_SECONDS if said.after is None else SHORTEST_SECONDS)
            and all(self._is_shown(each.phrase) for each in self._to_settle if each.phrase < phrase)
        }

    def _end_what_left(self) -> None:
        over = [recording for recording in self._going.values() if recording.left]
        for recording in over:
            del self._going[recording.id]
            for said in recording.open:
                if said.seconds >= SHORTEST_SECONDS:
                    self._ended(said)
        if over:
            self._look_again_at_what_waits()

    def _look_again_at_what_waits(self) -> None:
        for said in list(self._waiting.values()):
            self._ended(said)

    def _choose_the_ear(self, now: float) -> None:
        before, may_be = self._ear, [recording for recording in self._going.values() if recording.keeps_up(now)]
        self._ear = before if before in may_be else None
        clearest = max(may_be, key=lambda each: each.clearness.decibels, default=None)
        if clearest is not None and (self._ear is None or clearest.clearness.is_well_above(self._ear.clearness)):
            self._ear = clearest
        if before is not None and before is not self._ear:
            self._look_again_at_what_waits()
            for said in before.open:
                self._hand_over(said)

    def _hand_over(self, said: Speech) -> None:
        news = self._news_in(said, heard=self._counted_or_open_on_the_ear)
        if news.parts and news.end_heard_as is not None:
            for front in said.recording.cut(said, at=news.parts[-1].to):
                self._ended(front)
        elif not said.recording.left:
            self._goes(said)

    @property
    def _counted_or_open_on_the_ear(self) -> Sequence[Speech]:
        open_on_the_ear = () if self._ear is None else self._ear.open
        return [*self._counted.values(), *(replace(said, to=math.inf) for said in open_on_the_ear)]

    def _number(self, key: PhraseKey) -> PhraseId:
        return self._numbers.setdefault(key, PhraseId(len(self._numbers) + 1))

    def _carries_on(self, said: Speech) -> CarriesOn | None:
        if said.after is None:
            return None
        return CarriesOn(self._number(self._heard_as.get(said.after, said.after)), said.pause)

    def _goes(self, said: Speech) -> None:
        phrase = self._number(said.key)
        self._over(phrase, PhraseGone(phrase, self._carries_on(said)))

    def _over(self, phrase: PhraseId, news: SettledPhrase | PhraseGone) -> None:
        for talking in self._live:
            talking.pop(phrase, None)
        self._take(news)

    @property
    def _live(self) -> Sequence[dict[PhraseId, _Talking]]:
        return [self._talking] if self._being_heard is None else [self._talking, self._being_heard]

    def _ended(self, said: Speech) -> None:
        self._waiting.pop(said.key, None)
        news = self._news_in(said, heard=self._counted.values())
        beside_the_ear = self._news_in(said, heard=self._counted_or_open_on_the_ear)
        if beside_the_ear.parts and said.after not in self._waiting:
            self._counts(news.parts)
        else:
            if news.parts:
                self._waiting[said.key] = said
            news = beside_the_ear
            self._goes(said)
        if news.end_heard_as is None:
            self._heard_as.pop(said.key, None)
        else:
            self._heard_as[said.key] = news.end_heard_as

    def _counts(self, parts: Sequence[Speech]) -> None:
        for part in parts:
            self._counted[part.key] = part
            self._to_settle.append(
                _Ended(self._number(part.key), self._carries_on(part), self._through_the_clearest(part))
            )

    def _news_in(self, said: Speech, *, heard: Collection[Speech]) -> _News:
        heard_of_it = sorted(_heard_of(said, heard), key=lambda each: each.since)
        if not heard_of_it:
            return _News([said], None)
        parts, since, after = list[Speech](), said.since, None
        for each in heard_of_it:
            parts += _worth_hearing(said, since, to=each.since, after=after)
            if each.to > since:
                since, after = each.to, each.by
        last = _worth_hearing(said, since, to=said.to, after=after)
        parts += last
        return _News(
            [part.with_parts_to_come(len(parts) - number) for number, part in enumerate(parts, start=1)],
            None if last else after,
        )

    def _through_the_clearest(self, said: Speech) -> Sequence[Stretch]:
        heard = [(said.recording, said.recording.stretch(said))] + [
            (recording, stretch)
            for recording in self._going.values()
            if recording is not said.recording and (stretch := recording.also_heard(said)) is not None
        ]
        clearest_first = sorted(heard, key=lambda each: -each[0].clearness.of(each[1].voice))
        return [stretch for _, stretch in clearest_first[:_MOST_RECORDINGS]]

    def _forget_what_every_recording_is_past(self) -> None:
        waiting = self._waiting.values()
        since = min(
            [*(each.past for each in self._going.values()), *(said.since for said in waiting)], default=math.inf
        )
        self._counted = {key: said for key, said in self._counted.items() if said.to >= since - PHONES_APART_SECONDS}
        for recording in self._going.values():
            recording.forget_before(
                since,
                still_needed=min((said.since for said in waiting if said.recording is recording), default=math.inf),
            )


def _worth_hearing(said: Speech, since: float, *, to: float, after: PhraseKey | None) -> Sequence[Speech]:
    if to - since < _WORTH_HEARING_SECONDS:
        return ()
    part = said.part(since, to=to, after=after)
    return (part,) if part.seconds >= _WORTH_HEARING_SECONDS else ()


def _heard_of(said: Speech, heard: Collection[Speech]) -> Iterator[_Heard]:
    around = replace(said, since=said.since - PHONES_APART_SECONDS, to=said.to + PHONES_APART_SECONDS)
    near: dict[Recording, list[Speech]] = {}
    for other in heard:
        if other.recording is not said.recording and _shared(other, around):
            near.setdefault(other.recording, []).append(other)
    for recording, phrases in near.items():
        if (late := recording.late(said)) is not None:
            for phrase in phrases:
                if _shared(said.later_by(late), phrase):
                    yield _Heard(phrase.since - late, phrase.to - late, phrase.key)
        elif _heard_at_once(said, phrases) > _HEARD_ALREADY * said.seconds:
            yield _Heard(said.since, said.to, max(phrases, key=lambda each: _shared(each, said)).key)


def _heard_at_once(said: Speech, phrases: Sequence[Speech]) -> float:
    return sum(_shared(said, one, other) for one, other in itertools.combinations(phrases, 2))


def _shared(*said: Speech) -> float:
    return max(0.0, min(each.to for each in said) - max(each.since for each in said))
