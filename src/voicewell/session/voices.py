import itertools
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

import numpy as np
import numpy.typing as npt

from voicewell.session.ids import TurnId, VoiceNumber
from voicewell.shared.desk_link import EnrolledVoice, VoiceId
from voicewell.shared.voiceprints import ONE_PERSON, direction, likeness

__all__ = ["Voices", "WhoIsWho"]

_SURELY_THEM = 0.6
_LIKE_NOBODY = 0.2
_LITTLE_SECONDS = 0.5
_TELLING_SECONDS = 1.5
_REMEMBERED_COUNTS_AS_SECONDS = 10.0
_LEAST_SECONDS = 0.01
_ANY_DIFFERENCE = 1e-6

type _Vector = npt.NDArray[np.float64]


@dataclass(frozen=True)
class WhoIsWho:
    said: Mapping[TurnId, VoiceNumber | None]
    names: Mapping[VoiceNumber, str]
    remembered: Mapping[VoiceId, EnrolledVoice]


@dataclass(frozen=True)
class _Heard:
    direction: _Vector
    seconds: float


@dataclass(frozen=True)
class _SoFar:
    heard: _Heard
    voice: VoiceNumber | None


@dataclass(frozen=True)
class _Whole:
    heard: _Heard
    voice: VoiceNumber


@dataclass(frozen=True)
class _Named:
    heard: _Heard
    voice: VoiceNumber


type _Turn = _SoFar | _Whole | _Named


@dataclass(frozen=True)
class _Sound:
    remembered: _Vector
    heard: _Vector
    seconds: float

    @property
    def direction(self) -> _Vector:
        return direction(self.remembered + self.heard)

    @property
    def known_seconds(self) -> float:
        return self.seconds + float(np.linalg.norm(self.remembered))


@dataclass(frozen=True)
class _Person:
    voice: EnrolledVoice
    met_as: _Vector | None

    @property
    def direction(self) -> _Vector:
        return direction(np.array(self.voice.voiceprint)) if self.met_as is None else self.met_as


@dataclass(frozen=True)
class _Remembered:
    person: VoiceId

    @property
    def people(self) -> tuple[VoiceId, ...]:
        return (self.person,)


@dataclass(frozen=True)
class _NamedForNow:
    text: str
    people: tuple[VoiceId, ...]


type _Name = _Remembered | _NamedForNow


class Voices:
    def __init__(
        self,
        enrolled: Sequence[EnrolledVoice],
        *,
        new_voice_id: Callable[[], VoiceId],
        tell: Callable[[WhoIsWho], None],
    ) -> None:
        self._new_voice_id = new_voice_id
        self._tell = tell
        self._turns: dict[TurnId, _Turn] = {}
        self._names: dict[VoiceNumber, _Name] = {}
        self._people = {voice.id: _Person(voice, direction(np.array(voice.voiceprint))) for voice in enrolled}
        self._numbers = map(VoiceNumber, itertools.count(1))

    def who_said(self, turn: TurnId) -> VoiceNumber | None:
        return self._turns[turn].voice if turn in self._turns else None

    def heard_so_far(self, turn: TurnId, voiceprint: Sequence[float], seconds: float) -> None:
        if not isinstance(self._turns.get(turn), _Whole | _Named):
            self._is_now(turn, _SoFar(_heard(voiceprint, seconds), None))
        self._look_again()

    def heard_whole(self, turn: TurnId, voiceprint: Sequence[float], seconds: float) -> None:
        heard, before = _heard(voiceprint, seconds), self._turns.get(turn)
        if isinstance(before, _Named):
            self._is_now(turn, _Named(heard, before.voice))
        else:
            was = before.voice if isinstance(before, _Whole) else None
            self._is_now(turn, _Whole(heard, self._whose(turn, heard, was=was)))
        self._look_again()

    def gone(self, turn: TurnId) -> None:
        if turn in self._turns and not isinstance(self._turns[turn], _Named):
            del self._turns[turn]
            self._look_again()

    def _is_now(self, turn: TurnId, said: _Turn) -> None:
        self._turns[turn] = said

    def _takes_name(self, voice: VoiceNumber, name: _Name) -> None:
        self._names[voice] = name

    def _is_someone(self, known: VoiceId, person: _Person) -> None:
        self._people[known] = person

    def _whose(self, turn: TurnId, heard: _Heard, *, was: VoiceNumber | None) -> VoiceNumber:
        others = self._sounds_but_of(turn)
        likeliest = self._likeliest(heard, others, lambda known_seconds: self._needed(heard, known_seconds))
        if likeliest is not None:
            return self._here(likeliest)
        if was is None or was in others or was in self._names:
            return next(self._numbers)
        return was

    def _look_again(self) -> None:
        while self._move_turns() or self._join_two():
            pass
        for turn, said in list(self._turns.items()):
            if isinstance(said, _SoFar):
                likeliest = self._likeliest(said.heard, self._sounds(), lambda _known_seconds: ONE_PERSON)
                self._is_now(turn, replace(said, voice=None if likeliest is None else self._here(likeliest)))
        self._tell_all()

    def _likeliest(
        self, heard: _Heard, sounds: Mapping[VoiceNumber, _Sound], needed: Callable[[float], float]
    ) -> VoiceNumber | VoiceId | None:
        alike: list[tuple[float, VoiceNumber | VoiceId]] = [
            (likeness, voice)
            for voice, sound in sounds.items()
            if (likeness := float(sound.direction @ heard.direction)) >= needed(sound.known_seconds)
        ]
        alike += [
            (likeness, known)
            for known, person in self._not_among(sounds).items()
            if (likeness := float(person.direction @ heard.direction)) >= ONE_PERSON
        ]
        return max(alike, key=lambda each: each[0], default=(0.0, None))[1]

    def _needed(self, heard: _Heard, known_seconds: float) -> float:
        if heard.seconds < _LITTLE_SECONDS:
            return -math.inf
        return self._needed_from(min(heard.seconds, known_seconds))

    def _needed_from(self, seconds: float) -> float:
        return ONE_PERSON if seconds >= _TELLING_SECONDS else _LIKE_NOBODY

    def _here(self, who: VoiceNumber | VoiceId) -> VoiceNumber:
        if isinstance(who, int):
            return who
        for voice, name in self._names.items():
            if who in name.people:
                return voice
        voice = next(self._numbers)
        self._recognise(voice, who)
        return voice

    def _recognise(self, voice: VoiceNumber, known: VoiceId) -> None:
        self._let_go_of(known)
        self._takes_name(voice, _Remembered(known))

    def _not_among(self, voices: Iterable[VoiceNumber]) -> dict[VoiceId, _Person]:
        here = {person for voice in voices if voice in self._names for person in self._names[voice].people}
        return {known: person for known, person in self._people.items() if known not in here}

    def _sounds(self) -> dict[VoiceNumber, _Sound]:
        return self._sounds_of(self._turns.values())

    def _sounds_but_of(self, turn: TurnId) -> dict[VoiceNumber, _Sound]:
        return self._sounds_of(each for number, each in self._turns.items() if number != turn)

    def _sounds_of(self, turns: Iterable[_Turn]) -> dict[VoiceNumber, _Sound]:
        by_voice: dict[VoiceNumber, list[_Heard]] = {}
        for turn in turns:
            if isinstance(turn, _Whole | _Named):
                by_voice.setdefault(turn.voice, []).append(turn.heard)
        return {voice: self._sound(voice, heard) for voice, heard in by_voice.items()}

    def _sound(self, voice: VoiceNumber, each_heard: Sequence[_Heard]) -> _Sound:
        seconds = np.array([each.seconds for each in each_heard])
        heard: _Vector = seconds @ np.array([each.direction for each in each_heard])
        people = self._names[voice].people if voice in self._names else ()
        met_as = [met_as for person in people if (met_as := self._people[person].met_as) is not None]
        remembered: _Vector = _REMEMBERED_COUNTS_AS_SECONDS * np.sum([np.zeros_like(heard), *met_as], axis=0)
        return _Sound(remembered, heard, float(seconds.sum()))

    def _move_turns(self) -> bool:
        sounds = self._sounds()
        voices = {voice: place for place, voice in enumerate(sounds)}
        free = [
            (number, turn)
            for number, turn in self._turns.items()
            if isinstance(turn, _Whole) and sounds[turn.voice].known_seconds > turn.heard.seconds + _ANY_DIFFERENCE
        ]
        if not free:
            return False
        alike = (
            np.array([turn.heard.direction for _, turn in free]) @ np.array([s.direction for s in sounds.values()]).T
        )
        moved = False
        for (number, turn), likenesses in zip(free, alike, strict=True):
            likeliest = int(likenesses.argmax())
            if likenesses[likeliest] > likenesses[voices[turn.voice]] + _ANY_DIFFERENCE:
                self._is_now(number, replace(turn, voice=list(sounds)[likeliest]))
                moved = True
        return moved

    def _join_two(self) -> bool:
        sounds = self._sounds()
        alike: list[tuple[float, VoiceNumber, VoiceNumber | VoiceId]] = [
            (likeness, one, other)
            for one, other in itertools.combinations(sounds, 2)
            if not (one in self._names and other in self._names)
            and (likeness := float(sounds[one].direction @ sounds[other].direction)) >= ONE_PERSON
        ]
        alike += [
            (likeness, voice, known)
            for (voice, sound), (known, person) in itertools.product(sounds.items(), self._not_among(sounds).items())
            if voice not in self._names and (likeness := float(sound.direction @ person.direction)) >= ONE_PERSON
        ]
        if not alike:
            return False
        _, voice, who = max(alike, key=lambda each: each[0])
        if isinstance(who, int):
            self._join(voice, who)
        else:
            self._recognise(voice, who)
        return True

    def _join(self, one: VoiceNumber, other: VoiceNumber) -> VoiceNumber:
        sounds = self._sounds()
        joins, into = sorted((one, other), key=lambda voice: (voice in self._names, sounds[voice].seconds, -voice))
        for turn, said in list(self._turns.items()):
            if said.voice == joins:
                self._is_now(turn, replace(said, voice=into))
        return into

    def name(self, turn: TurnId, name: str, *, remember: bool) -> None:
        voice, text = self.who_said(turn), name.strip()
        if voice is None or not text:
            return
        as_heard, heard = self._as_now_heard(), self._turns[turn].heard
        if isinstance(self._turns[turn], _SoFar):
            self._is_now(turn, _Whole(heard, voice))
        if not self._speaks_for_all(turn, voice=voice, text=text):
            voice = next(self._numbers)
        self._is_now(turn, _Named(heard, voice))
        people = self._still_them(voice, text=text)
        for other in [other for other in self._sounds() if other != voice and self._is_called(other, text)]:
            people = (*self._names[other].people, *people)
            voice = self._join(voice, other)
        if remember:
            self._recognise(voice, self._remember(turn, text, people))
        else:
            people = tuple(dict.fromkeys((*people, *self._likeliest_called(text, people))))
            for person in people:
                self._let_go_of(person)
                self._is_someone(person, replace(self._people[person], voice=as_heard[person]))
            self._takes_name(voice, _NamedForNow(text, people))
        self._look_again()

    def _text(self, name: _Name) -> str:
        return self._people[name.person].voice.name if isinstance(name, _Remembered) else name.text

    def _is_called(self, voice: VoiceNumber, text: str) -> bool:
        return voice in self._names and _same(self._text(self._names[voice]), as_=text)

    def _speaks_for_all(self, turn: TurnId, *, voice: VoiceNumber, text: str) -> bool:
        heard, others = self._turns[turn].heard, self._sounds_but_of(turn).get(voice)
        if others is None:
            return True
        alike = likeness(others.heard, heard.direction)
        if voice not in self._names:
            return alike >= self._needed_from(min(heard.seconds, others.seconds))
        named = {number for number, each in self._turns.items() if isinstance(each, _Named) and each.voice == voice}
        if self._is_called(voice, text) or named == {turn}:
            return True
        return heard.seconds >= _TELLING_SECONDS and alike >= _SURELY_THEM

    def _still_them(self, voice: VoiceNumber, *, text: str) -> tuple[VoiceId, ...]:
        if voice not in self._names:
            return ()
        heard = self._sounds()[voice].heard
        return tuple(
            person
            for person in self._names[voice].people
            if self._is_called(voice, text)
            or (met_as := self._people[person].met_as) is None
            or likeness(heard, met_as) >= _SURELY_THEM
        )

    def _let_go_of(self, person: VoiceId) -> None:
        for voice, name in list(self._names.items()):
            if person in name.people:
                people = tuple(other for other in name.people if other != person)
                self._takes_name(voice, _NamedForNow(self._text(name), people))

    def _forget(self, person: VoiceId) -> None:
        self._let_go_of(person)
        self._people.pop(person, None)

    def _likeliest_called(self, text: str, people: Sequence[VoiceId]) -> tuple[VoiceId, ...]:
        called_so = [known for known, person in self._people.items() if _same(person.voice.name, as_=text)]
        return (*(person for person in people if person in called_so), *called_so, *people)[:1]

    def _remember(self, turn: TurnId, name: str, people: Sequence[VoiceId]) -> VoiceId:
        called_so = self._likeliest_called(name, people)
        them = called_so[0] if called_so else self._newly_enrolled(self._turns[turn].heard, name)
        for person in {*people} - {them}:
            if not _same(self._people[person].voice.name, as_=name):
                self._forget(person)
        was = self._people[them]
        self._is_someone(them, replace(was, voice=replace(was.voice, name=name)))
        return them

    def _newly_enrolled(self, heard: _Heard, name: str) -> VoiceId:
        voice = EnrolledVoice(self._new_voice_id(), name, tuple(heard.direction.tolist()))
        self._is_someone(voice.id, _Person(voice, None))
        return voice.id

    def changed_elsewhere(self, voice_id: VoiceId, voice: EnrolledVoice | None) -> None:
        if voice is None:
            self._forget(voice_id)
        elif voice_id in self._people:
            self._is_someone(voice_id, replace(self._people[voice_id], voice=voice))
        self._tell_all()

    def _tell_all(self) -> None:
        said = {turn: each.voice for turn, each in self._turns.items()}
        here = set(said.values())
        names = {voice: self._text(name) for voice, name in self._names.items() if voice in here}
        self._tell(WhoIsWho(said, names, self._as_now_heard()))

    def _as_now_heard(self) -> dict[VoiceId, EnrolledVoice]:
        now = {known: person.voice for known, person in self._people.items()}
        named = {turn.voice for turn in self._turns.values() if isinstance(turn, _Named)}
        for voice, sound in self._sounds().items():
            if not isinstance(name := self._names.get(voice), _Remembered):
                continue
            known, heard, met_as = name.person, direction(sound.heard), self._people[name.person].met_as
            tells = sound.seconds >= _TELLING_SECONDS
            if met_as is None:
                now[known] = _sounding(now[known], heard)
            elif voice in named or (tells and likeness(heard, met_as) >= _SURELY_THEM):
                now[known] = _sounding(now[known], met_as + heard)
        return now


def _heard(voiceprint: Sequence[float], seconds: float) -> _Heard:
    return _Heard(direction(np.array(voiceprint)), max(seconds, _LEAST_SECONDS))


def _sounding(voice: EnrolledVoice, like: _Vector) -> EnrolledVoice:
    return replace(voice, voiceprint=tuple(direction(like).tolist()))


def _same(name: str, *, as_: str) -> bool:
    return name.casefold() == as_.casefold()
