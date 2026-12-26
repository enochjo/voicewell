from collections.abc import Callable, Sequence
from dataclasses import dataclass

from voicewell.session.hearing import Heard
from voicewell.session.transcript.changes import VoiceName
from voicewell.session.transcript.drift import DriftWatch
from voicewell.session.transcript.events import (
    LeftBy,
    LocalSpeakerAsked,
    SpeakerDecided,
    SpeakersAsked,
    TranscriptEvent,
    TurnFound,
    TurnGiven,
    VoicesMerged,
    VoiceThen,
    WordGiven,
)
from voicewell.session.transcript.local_speakers import LocalSpeaker, Phone, Stretch
from voicewell.session.transcript.voice_decision import LastAsked, VoiceDecisionNumbers
from voicewell.session.transcript.voices import Answer, EnrolledChanged, Voices
from voicewell.session.transcript.word_scorer import HeardWord
from voicewell.session.watcher import Watcher
from voicewell.shared.desk_link import EnrolledVoice, VoiceId


@dataclass(frozen=True)
class Merged:
    merged: int
    into: int
    was: int | None
    now: int | None


@dataclass(frozen=True)
class Moved:
    was: int
    into: int
    _local: LocalSpeaker
    _kept: tuple[LocalSpeaker, ...]

    def took(self, phone: str, start: float, *, end: float) -> bool:
        everyone = (self._local, *self._kept)
        theirs = [one for one in everyone if one.phone == phone] or everyone
        return max(theirs, key=lambda one: (_covered(one, start, end=end), -_apart(one, start, end=end))) is self._local


class WhoSaidIt:
    def __init__(
        self,
        enrolled: Sequence[EnrolledVoice],
        decision: VoiceDecisionNumbers,
        remembered_seconds: float,
        *,
        follow: Callable[[Merged | Moved], None],
        watcher: Watcher[TranscriptEvent],
    ) -> None:
        self._follow = follow
        self._watcher = watcher
        self._remembered_seconds = remembered_seconds
        self._phones: dict[str, Phone] = {}
        self._locals: list[LocalSpeaker] = []
        self._last_asked = LastAsked[LocalSpeaker]()
        self._voices = Voices(enrolled, decision)
        self._numbers: dict[int, int] = {}
        self._drift = DriftWatch(decision, self._voices, watcher)
        self._names_given: dict[int, str] = {}
        self._told_given: dict[LocalSpeaker, int] = {}

    def hear(self, heard: Sequence[Heard]) -> None:
        heard_now = [local for one in heard for local in self._hear_phone(one)]
        if self._watcher.keeps:
            self._watcher.saw(SpeakersAsked(tuple(_asked(local) for local in self._locals)))
        leaving = dict.fromkeys(
            min(local, other, key=lambda one: one.pooled.seconds)
            for local in heard_now
            if local.voice is not None
            for other in self._voices.heard_at_once_in_its_voice(local)
        )
        for local in sorted(leaving, key=lambda local: -local.pooled.seconds):
            self._revisit(local)
        for local in self._last_asked.ask_changed({local: local.pooled for local in self._locals}):
            if local.voice is None:
                answer = self._voices.join(local)
                self._tell_decided(local, None, answer)
            else:
                self._revisit(local)
        self._drift.watch(self._locals, self._called)
        if self._watcher.keeps:
            for local in self._locals:
                self._tell_given(local, local.stretches[self._told_given.get(local, 0) :])
                self._told_given[local] = len(local.stretches)

    def heard_to_the_end(self, phone: str) -> None:
        if phone in self._phones:
            for local in self._phones[phone].speakers.values():
                self._watcher.saw(TurnFound(local.phone, local.speaker, *local.stretches[-1]))

    def voice_of(self, phone: str, start: float, *, end: float) -> int | None:
        likeliest = self._phones[phone].speaker_of(start, end=end)
        return None if likeliest is None else likeliest.local.voice

    def tell_whose(self, word: HeardWord) -> None:
        likeliest = self._phones[word.phone].speaker_of(word.start, end=word.end)
        assert likeliest is not None, "a word picked is a voice's"
        self._watcher.saw(WordGiven(word, likeliest.local.speaker, likeliest.chance))

    def talking(self, phone: str, start: float, *, end: float) -> list[tuple[int, float]]:
        return [
            (local.voice, since)
            for local, since in self._phones[phone].talking(start, end=end)
            if local.voice is not None
        ]

    def number(self, voice: int) -> int:
        return self._numbers.setdefault(voice, max(self._numbers.values(), default=0) + 1)

    def number_of(self, voice: int) -> int | None:
        return self._numbers.get(voice)

    def name(self, number: int, name: str, *, remember: bool) -> None:
        for voice in [one for one, its in self._numbers.items() if its == number and one in self._voices]:
            for merge in self._voices.name(voice, name, remember=remember):
                self._merged(merge.merged, into=merge.into, left_by=None)

    def changed_elsewhere(self, voice_id: VoiceId, voice: EnrolledVoice | None) -> None:
        self._voices.changed_elsewhere(voice_id, voice)

    def names_changed(self) -> tuple[VoiceName, ...]:
        given = self._names_given
        self._names_given = {
            self._numbers[voice]: name for voice, name in self._voices.named().items() if voice in self._numbers
        }
        return tuple(VoiceName(voice, name) for voice, name in self._names_given.items() if given.get(voice) != name)

    def enrolled_changed(self) -> EnrolledChanged:
        return self._voices.enrolled_changed()

    def _hear_phone(self, heard: Heard) -> list[LocalSpeaker]:
        if heard.phone not in self._phones:
            self._phones[heard.phone] = Phone(heard.phone, self._remembered_seconds, watched=self._watcher.keeps)
        talked = self._phones[heard.phone].hear(heard)
        for local, ended in talked:
            if local not in self._locals:
                self._locals.append(local)
            if ended is not None:
                self._watcher.saw(TurnFound(local.phone, local.speaker, *ended))
        return [local for local, _ in talked]

    def _revisit(self, local: LocalSpeaker) -> None:
        was = local.voice
        assert was is not None
        if (answer := self._voices.revisit(local)) is None:
            return
        self._tell_decided(local, was, answer)
        if was in self._voices:
            self._follow(Moved(was, answer.voice, local, self._voices.locals_of(was)))
        else:
            self._merged(was, into=answer.voice, left_by=LeftBy(local.phone, local.speaker))
        if self._watcher.keeps:
            forgotten = len(local.stretches) - len(local.remembered)
            self._tell_given(local, local.stretches[forgotten : self._told_given.get(local, 0)])

    def _merged(self, merged: int, *, into: int, left_by: LeftBy | None) -> None:
        told = VoicesMerged(self._called(merged), self._called(into), left_by)
        was, now = self._numbers.get(merged), self._numbers.get(into)
        if was is not None and now is None:
            self._numbers[into] = was
        self._follow(Merged(merged, into, was, now))
        self._watcher.saw(told)

    def _tell_decided(self, local: LocalSpeaker, was: int | None, answer: Answer) -> None:
        if self._watcher.keeps:
            seconds = sum(end - start for start, end in local.stretches)
            called_was, called = None if was is None else self._called(was), self._called(answer.voice)
            self._watcher.saw(
                SpeakerDecided(local.phone, local.speaker, seconds, called_was, called, answer.made, answer.chance)
            )

    def _tell_given(self, local: LocalSpeaker, turns: Sequence[Stretch]) -> None:
        assert local.voice is not None, "a Local speaker is given a voice at the beat it is first heard"
        for start, end in turns:
            self._watcher.saw(TurnGiven(local.phone, local.speaker, start, end, self._called(local.voice)))

    def _called(self, voice: int) -> VoiceThen:
        return VoiceThen(self._numbers.get(voice), voice, self._voices.named().get(voice))


def _asked(local: LocalSpeaker) -> LocalSpeakerAsked:
    start, end = local.stretches[-1]
    pooled = local.pooled
    return LocalSpeakerAsked(local.phone, local.speaker, start, end, tuple(pooled.summed.tolist()), pooled.seconds)


def _covered(local: LocalSpeaker, start: float, *, end: float) -> float:
    return sum(max(0.0, min(end, to) - max(start, since)) for since, to in local.stretches)


def _apart(local: LocalSpeaker, start: float, *, end: float) -> float:
    return min(max(since - end, start - to, 0.0) for since, to in local.stretches)
