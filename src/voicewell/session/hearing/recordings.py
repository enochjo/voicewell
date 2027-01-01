import itertools
import math
from array import array
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from typing import Protocol

import torch

from voicewell.session.hearing.lining_up import MOST_LATE_SECONDS
from voicewell.session.hearing.phrases import CarriesOn, News, Phrase
from voicewell.session.hearing.recording import Recording
from voicewell.session.hearing.speech import WordsWanted
from voicewell.session.hearing.talked import Span
from voicewell.session.ids import PhraseId
from voicewell.session.listener import (
    TELLS_WHO_SECONDS,
    DiarizerStep,
    Heard,
    HeardAs,
    Listener,
    RecordingId,
    Streaming,
    Stretch,
    Word,
)

_MOST_RECORDINGS = 3
_TOLD_BETTER_BY = 2.0
_SHOWN_AFTER_SECONDS = 0.8


@dataclass(frozen=True)
class LivePhrase:
    id: PhraseId
    carries_on: CarriesOn | None
    seconds_alone: float
    words: str
    voiceprint: tuple[float, ...]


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
class WhichWords:
    sounds: Sequence[Stretch]
    then: Callable[[Sequence[Sequence[Word]]], None]


@dataclass(frozen=True)
class HowTheySound:
    voices: Sequence[Stretch]
    then: Callable[[Sequence[tuple[float, ...]]], None]


@dataclass(frozen=True)
class WhatWasSaid:
    clearest_first: Sequence[Stretch]
    then: Callable[[Heard | None], None]


type AskAboutSound = WhichWords | HowTheySound | WhatWasSaid
type Ask = WhoTalks | AskAboutSound


async def answer(ask: AskAboutSound, listener: Listener) -> None:
    match ask:
        case WhichWords(sounds, then):
            then(await listener.words(sounds))
        case HowTheySound(voices, then):
            then(await listener.voiceprints(voices))
        case WhatWasSaid(clearest_first, then):
            then(await listener.settled(clearest_first))


@dataclass(frozen=True)
class _Sounds:
    seconds: float
    voiceprint: tuple[float, ...]


@dataclass(frozen=True)
class _Ended:
    phrase: Phrase
    span: Span
    clearest_first: Sequence[Stretch]


@dataclass(frozen=True)
class _ToTell:
    gone: Sequence[PhraseId]
    said: Mapping[PhraseId, tuple[Phrase, Stretch]]
    ended: Sequence[_Ended]


class Recordings:
    def __init__(
        self,
        streaming: Streaming,
        *,
        began: datetime,
        take: Callable[[LivePhrase | SettledPhrase | PhraseGone], None],
    ) -> None:
        self._streaming = streaming
        self._began = began
        self._take = take
        self._numbers = itertools.count(1)
        self._going: dict[RecordingId, Recording] = {}
        self._ear: Recording | None = None
        self._sounds: dict[PhraseId, _Sounds] = {}
        self._to_settle = deque[_Ended]()
        self._news = list[_ToTell]()
        self._is_told_who = self._is_told_words = self._is_settling = False

    @property
    def all_heard(self) -> bool:
        return (
            not self._going
            and not self._to_settle
            and not self._news
            and not self._is_told_words
            and not self._is_settling
        )

    def arrived(self, recording: RecordingId, samples: array[int], *, rate: int, at: float) -> None:
        if recording not in self._going:
            self._going[recording] = Recording(
                recording, rate, streaming=self._streaming, new=lambda: PhraseId(next(self._numbers))
            )
        self._going[recording].arrived(samples, at=at)

    def leave(self, recording: RecordingId) -> None:
        if recording in self._going:
            self._going[recording].leave()

    def let_go(self) -> None:
        self._ear = None
        self._going.clear()

    def to_ask(self) -> Sequence[Ask]:
        asks = list[Ask]()
        if not self._is_told_who and (steps := [*self._next_steps()]):
            self._is_told_who = True
            asks.append(WhoTalks(steps, partial(self._told_who_talks, steps)))
        if not self._is_told_words:
            for recording in self._going.values():
                if (news := recording.speech.rested()) is not None:
                    self._tell(recording, news)
            self._let_go_of_what_is_heard_out()
            if self._news:
                self._is_told_words = True
                asks.append(self._how_they_sound())
            elif wanted := self._words_wanted():
                self._is_told_words = True
                sounds = [Stretch(recording, each.sound, (), each.sound) for recording, each in wanted.items()]
                asks.append(WhichWords(sounds, partial(self._told_words, wanted)))
        if not self._is_settling and self._to_settle:
            self._is_settling = True
            ended = self._to_settle.popleft()
            asks.append(WhatWasSaid(ended.clearest_first, partial(self._told_what_was_said, ended)))
        return asks

    def _next_steps(self) -> Sequence[DiarizerStep]:
        return [step for recording in self._going.values() if (step := recording.next_step()) is not None]

    def _words_wanted(self) -> Mapping[RecordingId, WordsWanted]:
        return {
            recording.id: wanted
            for recording in self._going.values()
            if not recording.is_behind
            and (wanted := recording.speech.words_wanted(can_wait=self._is_settling)) is not None
        }

    def _told_who_talks(self, steps: Sequence[DiarizerStep], chances: Sequence[torch.Tensor], *, now: float) -> None:
        self._is_told_who = False
        for step, chance in zip(steps, chances, strict=True):
            if (recording := self._going.get(step.recording)) is not None:
                recording.heard(step, chance)
        self._choose_the_ear(now)
        self._take_what_is_new()

    def _choose_the_ear(self, now: float) -> None:
        for recording in self._going.values():
            recording.speech.is_stalled = not recording.left and not recording.keeps_up(now)
        before = self._ear
        if before is not None and before.left:
            return
        self._ear = self._heard_best(now)
        if before is not None and self._ear not in {before, None}:
            for recording in self._going.values():
                if recording is not self._ear and not recording.left and recording.speech.goes_on:
                    self._tell(recording, recording.stops())

    def _heard_best(self, now: float) -> Recording | None:
        ear, may_be = self._ear, [recording for recording in self._going.values() if recording.keeps_up(now)]
        clearest = max(may_be, key=lambda each: each.clearness.decibels, default=None)
        if ear is None or ear not in may_be or clearest is None:
            return clearest
        gives_way = not ear.speech.goes_on and clearest.clearness.is_well_above(ear.clearness)
        return clearest if gives_way else ear

    def _take_what_is_new(self) -> None:
        ear = self._ear
        first = [] if ear is None else [ear]
        for recording in [*first, *(each for each in self._going.values() if each is not ear)]:
            beside = None if recording is ear else ear
            others = [other.speech.talked for other in self._going.values() if other is not recording]
            while recording.to_take and (beside is None or self._may_follow(recording, ear=beside)):
                who = recording.to_take.pop(0)
                recording.speech.takes(
                    who, already_heard_by=others, lined_up_beside=None if beside is None else beside.speech.talked
                )

    @staticmethod
    def _may_follow(recording: Recording, *, ear: Recording) -> bool:
        return recording.time_of(recording.to_take[0]) <= ear.speech.sure_to - MOST_LATE_SECONDS

    def _told_words(self, wanted: Mapping[RecordingId, WordsWanted], words: Sequence[Sequence[Word]]) -> None:
        self._is_told_words = False
        for (recording_id, each), said in zip(wanted.items(), words, strict=True):
            recording = self._going.get(recording_id)
            if recording is not None and (news := recording.speech.hears(each, said)) is not None:
                self._tell(recording, news)

    def _tell(self, recording: Recording, news: News) -> None:
        said = {
            phrase.id: (phrase, stretch)
            for phrase in (*news.ended, *news.open)
            if phrase.words and (stretch := self._stretch(recording, phrase, by=recording)) is not None
        }
        if news.open and news.open[-1].id in said and not self._is_worth_showing(news.open[-1]):
            del said[news.open[-1].id]
        ended = [
            _Ended(
                phrase,
                recording.speech.talked.times(phrase)[0],
                self._through_the_clearest(recording, phrase),
            )
            for phrase in news.ended
        ]
        if news.gone or said or ended:
            self._news.append(_ToTell(news.gone, said, ended))

    def _is_worth_showing(self, phrase: Phrase) -> bool:
        seconds = self._streaming.seconds(len(phrase.frames))
        return phrase.id in self._sounds or phrase.carries_on is not None or seconds >= _SHOWN_AFTER_SECONDS

    def _how_they_sound(self) -> HowTheySound:
        news, self._news = self._news, []
        unsure = {
            phrase: stretch
            for each in news
            for phrase, (_, stretch) in each.said.items()
            if (sounds := self._sounds.get(phrase)) is None
            or sounds.seconds < min(TELLS_WHO_SECONDS, stretch.seconds_alone / _TOLD_BETTER_BY)
        }
        return HowTheySound([*unsure.values()], partial(self._told_how_they_sound, news, unsure))

    def _told_how_they_sound(
        self,
        news: Sequence[_ToTell],
        unsure: Mapping[PhraseId, Stretch],
        voiceprints: Sequence[tuple[float, ...]],
    ) -> None:
        self._is_told_words = False
        for (phrase_id, stretch), voiceprint in zip(unsure.items(), voiceprints, strict=True):
            self._sounds[phrase_id] = _Sounds(stretch.seconds_alone, voiceprint)
        for each in news:
            for phrase_id in each.gone:
                self._sounds.pop(phrase_id, None)
                self._take(PhraseGone(phrase_id, None))
            for phrase, stretch in each.said.values():
                self._take(
                    LivePhrase(
                        phrase.id,
                        phrase.carries_on,
                        stretch.seconds_alone,
                        phrase.words,
                        self._sounds[phrase.id].voiceprint,
                    )
                )
            for ended in each.ended:
                self._sounds.pop(ended.phrase.id, None)
                self._to_settle.append(ended)

    def _told_what_was_said(self, ended: _Ended, heard: Heard | None) -> None:
        self._is_settling = False
        phrase = ended.phrase
        if heard is None:
            self._take(PhraseGone(phrase.id, phrase.carries_on))
            return
        start, end = (self._began + timedelta(seconds=at) for at in (ended.span.since, ended.span.to))
        seconds_alone = ended.clearest_first[0].seconds_alone
        said = SaidPhrase(phrase.id, phrase.carries_on, seconds_alone, heard.hearings, heard.voiceprint, start, end)
        self._take(SettledPhrase(said, judge=heard))

    def _through_the_clearest(self, by: Recording, phrase: Phrase) -> Sequence[Stretch]:
        heard = [
            (recording, stretch)
            for recording in self._going.values()
            if (stretch := self._stretch(recording, phrase, by=by)) is not None
        ]
        clearest_first = sorted(heard, key=lambda each: -each[0].clearness.of(each[1].voice))
        return [stretch for _, stretch in clearest_first[:_MOST_RECORDINGS]]

    def _stretch(self, recording: Recording, phrase: Phrase, *, by: Recording) -> Stretch | None:
        heard = recording.speech.talked.heard_at(by.speech.talked.times(phrase), by=by.speech.talked)
        return None if heard is None else Stretch(recording.id, heard.whole, heard.alone, heard.around)

    def _let_go_of_what_is_heard_out(self) -> None:
        if self._ear is not None and self._ear.is_heard_out:
            self._ear = None
            self._take_what_is_new()
        over = [recording for recording in self._going.values() if recording.is_heard_out]
        for recording in over:
            others = [other for other in self._going.values() if other is not recording]
            if all(other.speech.past >= recording.speech.past or other.is_heard_out for other in others):
                del self._going[recording.id]
        since = min((recording.speech.past for recording in self._going.values()), default=math.inf)
        for recording in self._going.values():
            recording.forget_before(since)
