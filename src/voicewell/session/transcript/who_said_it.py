"""Who said it: every rule about which Voice each Local speaker is, and so each word and Saved line, in one place, so
the rest of the Transcript asks only it about voices."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from voicewell.session.hearing import Heard
from voicewell.session.transcript.changes import VoiceName
from voicewell.session.transcript.drift import DriftWatch
from voicewell.session.transcript.events import (
    LocalSpeakerAsked,
    SpeakerDecided,
    SpeakersAsked,
    TurnFound,
    TurnGiven,
    VoicesMerged,
    VoiceThen,
    WordGiven,
)
from voicewell.session.transcript.local_speakers import LocalSpeaker, Phone, Stretch
from voicewell.session.transcript.voice_decision import VoiceDecisionNumbers, to_ask
from voicewell.session.transcript.voices import Answer, Voices
from voicewell.session.transcript.word_scorer import HeardWord
from voicewell.session.watcher import Watcher
from voicewell.shared.desk_link import EnrolledVoice


@dataclass(frozen=True)
class Merged:
    """The voice `merged` was merged into `into`. `was` is its number and `now` that of `into`, each None if it had none
    before; with one number between them, `into` has it from now on."""

    merged: int
    into: int
    was: int | None
    now: int | None


@dataclass(frozen=True)
class Moved:
    """A Local speaker moved from the voice `was`, which keeps others or its Enrolled voice, into `into`, taking its
    speech with it."""

    was: int
    into: int
    _local: LocalSpeaker
    _kept: tuple[LocalSpeaker, ...]

    def took(self, phone: str, start: float, end: float) -> bool:
        """Whether speech of `was` heard on the Phone named `phone` from `start` to `end` went with it: speech nearest its
        Turns rather than those of the Local speakers its voice kept."""
        everyone = (self._local, *self._kept)
        theirs = [one for one in everyone if one.phone == phone] or everyone
        return max(theirs, key=lambda one: _nearness(one, start, end)) is self._local


class WhoSaidIt:
    """Who said each word and line of a session: each Phone's Local speakers, each in its likeliest Voice by the Voice
    decision, asked again whenever its pooled speech changes; the Group's Enrolled voices are Voices from the start. A
    voice is numbered, so shown, once a word is kept for it. A Voice name given to two voices merges them, as does a
    voice's last Local speaker moving into another."""

    def __init__(
        self,
        enrolled: tuple[EnrolledVoice, ...],
        decision: VoiceDecisionNumbers,
        remembered_seconds: float,
        watcher: Watcher,
    ) -> None:
        self._watcher = watcher
        self._remembered_seconds = remembered_seconds
        self._phones: dict[str, Phone] = {}
        # Every Local speaker heard, in the order first heard, with the seconds of speech it held when the Voice decision
        # was last asked of it.
        self._locals: list[LocalSpeaker] = []
        self._asked: dict[LocalSpeaker, float] = {}
        # Every Voice a Local speaker joins, and each voice's number once a word is kept for it.
        self._voices = Voices(enrolled, decision)
        self._numbers: dict[int, int] = {}
        self._drift = DriftWatch(decision, self._voices, watcher)
        self._names_given: dict[int, str] = {}
        # How many of each Local speaker's Turns whoever watches was told are its voice's.
        self._told_given: dict[LocalSpeaker, int] = {}

    def hear(self, heard: Sequence[Heard]) -> Iterator[Merged | Moved]:
        """Hears `heard`'s Turns, putting each Local speaker in its likeliest Voice, and gives each merge and move as it is
        made. Each is followed before the next is asked for, as following one may number a voice."""
        heard_now = [local for one in heard for local in self._hear_phone(one)]
        if self._watcher.keeps:
            self._watcher.saw(SpeakersAsked(tuple(_asked(local) for local in self._locals)))
        # Two Local speakers heard at once on one Phone are never one Voice: the one with less speech leaves it.
        leaving = dict.fromkeys(
            min(local, other, key=lambda one: one.pooled.seconds)
            for local in heard_now
            if local.voice is not None
            for other in self._voices.heard_at_once_in_its_voice(local)
        )
        for local in sorted(leaving, key=lambda local: -local.pooled.seconds):
            yield from self._revisit(local)
        for local in to_ask({local: local.pooled for local in self._locals}, self._asked):
            if local.voice is None:
                answer = self._voices.join(local)
                self._tell_decided(local, None, answer)
            else:
                yield from self._revisit(local)
        self._drift.watch(self._locals, self._called)
        if self._watcher.keeps:
            for local in self._locals:
                self._tell_given(local, local.stretches[self._told_given.get(local, 0) :])
                self._told_given[local] = len(local.stretches)

    def heard_to_the_end(self, phone: str) -> None:
        """The Phone named `phone` is heard no more, so each of its Local speakers' last Turn ends with its Recording."""
        if phone in self._phones:
            for local in self._phones[phone].speakers.values():
                self._watcher.saw(TurnFound(local.phone, local.speaker, *local.stretches[-1]))

    def voice_of(self, phone: str, start: float, end: float) -> int | None:
        """The voice of what the Phone named `phone`, one heard, heard from `start` to `end`: its likeliest Local
        speaker's, or None with nobody heard there yet."""
        likeliest = self._phones[phone].speaker_of(start, end)
        return None if likeliest is None else likeliest[0].voice

    def tell_whose(self, word: HeardWord) -> None:
        """Tells whoever watches which Local speaker `word`, one picked, went to, and why."""
        likeliest = self._phones[word.phone].speaker_of(word.start, word.end)
        assert likeliest is not None, "a word picked is a voice's"
        local, chance = likeliest
        self._watcher.saw(WordGiven(word, local.speaker, chance))

    def talking(self, phone: str, start: float, end: float) -> list[tuple[int, float]]:
        """The voice of each Turn heard on the Phone named `phone`, partly within `start` to `end`, with when in it the
        Turn is first heard."""
        return [
            (local.voice, since) for local, since in self._phones[phone].talking(start, end) if local.voice is not None
        ]

    def number(self, voice: int) -> int:
        """`voice`'s number, numbering it next if it has none: a word is kept for it."""
        return self._numbers.setdefault(voice, max(self._numbers.values(), default=0) + 1)

    def number_of(self, voice: int) -> int | None:
        """`voice`'s number, or None while no word is kept for it."""
        return self._numbers.get(voice)

    def name(self, number: int, name: str) -> Iterator[Merged]:
        """Gives the Voice numbered `number` the Voice name `name`, and gives each merge it makes, each followed before the
        next is asked for. A number no voice has now, such as one just merged into another, names nobody."""
        for voice in [one for one, its in self._numbers.items() if its == number and one in self._voices]:
            for merged, into in self._voices.name(voice, name):
                yield from self._merged(merged, into, named_alike=True)

    def changed_elsewhere(self, voice_id: str, voice: EnrolledVoice | None) -> None:
        """Follows a change made elsewhere to the Enrolled voice whose id is `voice_id`: now `voice`, or forgotten."""
        self._voices.changed_elsewhere(voice_id, voice)

    def changed(self) -> tuple[tuple[VoiceName, ...], tuple[EnrolledVoice, ...], tuple[str, ...]]:
        """What changed since last given: each numbered voice's new Voice name, each of the Group's Enrolled voices to
        keep, and the id of each to forget."""
        given = self._names_given
        self._names_given = {
            self._numbers[voice]: name for voice, name in self._voices.named().items() if voice in self._numbers
        }
        names = tuple(VoiceName(voice, name) for voice, name in self._names_given.items() if given.get(voice) != name)
        return names, *self._voices.enrolled_changed()

    def _hear_phone(self, heard: Heard) -> list[LocalSpeaker]:
        """Hears `heard`, of one Phone, and gives the Local speaker of each part of a Turn there."""
        if heard.phone not in self._phones:
            self._phones[heard.phone] = Phone(heard.phone, self._remembered_seconds, watched=self._watcher.keeps)
        talked = self._phones[heard.phone].hear(heard)
        for local, ended in talked:
            if local not in self._locals:
                self._locals.append(local)
            if ended is not None:
                self._watcher.saw(TurnFound(local.phone, local.speaker, *ended))
        return [local for local, _ in talked]

    def _revisit(self, local: LocalSpeaker) -> Iterator[Merged | Moved]:
        """Asks the Voice decision again of `local`, in a voice already, and gives its move, if its likeliest answer is
        now another voice: a merge if its voice held nothing more."""
        was = local.voice
        assert was is not None
        if (answer := self._voices.revisit(local)) is None:
            return
        self._tell_decided(local, was, answer)
        if was in self._voices:
            yield Moved(was, answer.voice, local, self._voices.locals_of(was))
        else:
            yield from self._merged(was, answer.voice, named_alike=False)
        if self._watcher.keeps:
            forgotten = len(local.stretches) - len(local.remembered)
            self._tell_given(local, local.stretches[forgotten : self._told_given.get(local, 0)])

    def _merged(self, merged: int, into: int, *, named_alike: bool) -> Iterator[Merged]:
        """Numbers `into`, which `merged` was merged into among the voices, and gives the merge, made as a person gave both one
        name, or else as its last Local speaker moved."""
        told = VoicesMerged(self._called(merged), self._called(into), named_alike)
        was, now = self._numbers.get(merged), self._numbers.get(into)
        if was is not None and now is None:
            self._numbers[into] = was
        yield Merged(merged, into, was, now)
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


def _nearness(local: LocalSpeaker, start: float, end: float) -> tuple[float, float]:
    """How much of `start` to `end` `local`'s Turns cover, then how near the nearest lies, nearer being more."""
    covered = sum(max(0.0, min(end, to) - max(start, since)) for since, to in local.stretches)
    nearest = min(max(since - end, start - to, 0.0) for since, to in local.stretches)
    return covered, -nearest
