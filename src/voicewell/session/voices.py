import enum
import itertools
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

import numpy as np
import numpy.typing as npt

from voicewell.session.config import VoiceEntries
from voicewell.shared.desk_link import EnrolledVoice, VoiceId

__all__ = ["Voices", "VoicesChanged", "likeness"]

_REMEMBERED_COUNTS_AS_SECONDS = 10.0
_LEAST_SECONDS = 0.01
_ANY_DIFFERENCE = 1e-6

type _Vector = npt.NDArray[np.float64]


@dataclass(frozen=True)
class VoicesChanged:
    names: Mapping[int, str]
    moved: Mapping[int, int | None]
    keep: tuple[EnrolledVoice, ...]
    forget: tuple[VoiceId, ...]


@dataclass(frozen=True)
class _Said:
    direction: _Vector
    seconds: float
    settled: bool


@dataclass(frozen=True)
class _Sound:
    remembered: _Vector
    heard: _Vector
    seconds: float

    @property
    def direction(self) -> _Vector:
        return _direction(self.remembered + self.heard)

    @property
    def known_seconds(self) -> float:
        return self.seconds + float(np.linalg.norm(self.remembered))


@dataclass(frozen=True)
class _Person:
    voice: EnrolledVoice
    met_before: bool

    @property
    def sound(self) -> _Vector:
        return _REMEMBERED_COUNTS_AS_SECONDS * _direction(np.array(self.voice.voiceprint))


class _Named(enum.Enum):
    RECOGNISED = enum.auto()
    FOR_THE_SESSION = enum.auto()
    TO_REMEMBER = enum.auto()


@dataclass(frozen=True)
class _Name:
    text: str
    how: _Named
    by_turn: int | None
    person: VoiceId | None


class Voices:
    def __init__(self, entries: VoiceEntries, *, tell: Callable[[VoicesChanged], None]) -> None:
        self._entries = entries
        self._tell = tell
        self._said: dict[int, _Said] = {}
        self._said_by: dict[int, int] = {}
        self._given_names: dict[int, _Name] = {}
        self._people: dict[VoiceId, _Person] = {}
        self._made = 0
        self._told_names: Mapping[int, str] = {}
        self._told_said_by: Mapping[int, int | None] = {}
        self._told_people: dict[VoiceId, EnrolledVoice] = {}

    def enroll(self, voices: Sequence[EnrolledVoice]) -> None:
        self._people = {voice.id: _Person(voice, met_before=True) for voice in voices}
        self._told_people = {voice.id: voice for voice in voices}

    def who_said(self, turn: int) -> int | None:
        return self._said_by.get(turn)

    def heard(self, turn: int, voiceprint: Sequence[float], seconds: float, *, settled: bool) -> None:
        self._said[turn] = _Said(_direction(np.array(voiceprint)), max(seconds, _LEAST_SECONDS), settled)
        self._ask_who_said(turn)
        self._look_again()
        self._told_said_by = {**self._told_said_by, turn: self.who_said(turn)}
        self._tell_changes()

    def gone(self, turn: int) -> None:
        self._said.pop(turn, None)
        self._said_by.pop(turn, None)
        self._look_again()
        self._tell_changes()

    def _look_again(self) -> None:
        while self._move_turns() or self._join_two():
            pass
        for turn in [turn for turn, said in self._said.items() if not said.settled]:
            self._ask_who_said(turn)

    def _ask_who_said(self, turn: int) -> None:
        if turn in self._named_by:
            return
        said, was = self._said[turn], self._said_by.pop(turn, None)
        alike: list[tuple[float, int | VoiceId]] = [
            (float(sound.direction @ said.direction), voice)
            for voice, sound in self._sounds().items()
            if float(sound.direction @ said.direction) >= self._needed(said, sound.known_seconds)
        ]
        alike += [
            (likeness(person.sound, said.direction), known)
            for known, person in self._not_here().items()
            if likeness(person.sound, said.direction) >= self._entries.one_person
        ]
        if alike:
            _, likeliest = max(alike, key=lambda each: each[0])
            self._said_by[turn] = likeliest if isinstance(likeliest, int) else self._comes_in(likeliest, was)
        elif said.settled:
            is_free = was is not None and was not in self._said_by.values() and was not in self._given_names
            self._said_by[turn] = was if was is not None and is_free else self._new()

    def _needed(self, said: _Said, known_seconds: float) -> float:
        if not said.settled:
            return self._entries.one_person
        if said.seconds < self._entries.little_seconds:
            return 0.0
        tells = min(said.seconds, known_seconds) >= self._entries.telling_seconds
        return self._entries.one_person if tells else self._entries.like_nobody

    def _comes_in(self, known: VoiceId, was: int | None) -> int:
        if was is not None and was in self._given_names and self._given_names[was].person == known:
            return was
        voice = self._new()
        self._given_names[voice] = _Name(self._people[known].voice.name, _Named.RECOGNISED, None, known)
        return voice

    def _new(self) -> int:
        self._made += 1
        return self._made

    @property
    def _names(self) -> dict[int, _Name]:
        here = set(self._said_by.values())
        return {voice: name for voice, name in self._given_names.items() if voice in here}

    @property
    def _named_by(self) -> set[int]:
        return {
            name.by_turn
            for voice, name in self._names.items()
            if name.by_turn is not None and self.who_said(name.by_turn) == voice
        }

    def _not_here(self) -> dict[VoiceId, _Person]:
        here = {name.person for name in self._names.values()}
        return {known: person for known, person in self._people.items() if known not in here}

    def _sounds(self) -> dict[int, _Sound]:
        sounds: dict[int, _Sound] = {}
        for turn, voice in self._said_by.items():
            said = self._said[turn]
            if voice not in sounds:
                sounds[voice] = _Sound(self._remembered(voice, like=said.direction), np.zeros_like(said.direction), 0.0)
            if said.settled:
                was = sounds[voice]
                sounds[voice] = replace(
                    was, heard=was.heard + said.seconds * said.direction, seconds=was.seconds + said.seconds
                )
        return {voice: sound for voice, sound in sounds.items() if sound.known_seconds}

    def _remembered(self, voice: int, *, like: _Vector) -> _Vector:
        name = self._given_names.get(voice)
        person = None if name is None or name.person is None else self._people.get(name.person)
        return person.sound if person is not None and person.met_before else np.zeros_like(like)

    def _move_turns(self) -> bool:
        sounds, stay = self._sounds(), self._named_by
        voices, directions = list(sounds), np.array([sound.direction for sound in sounds.values()])
        moved = {}
        for turn, voice in self._said_by.items():
            said = self._said[turn]
            others_are_there = voice in sounds and sounds[voice].known_seconds > said.seconds + _ANY_DIFFERENCE
            if said.settled and others_are_there and turn not in stay:
                alike = directions @ said.direction
                likeliest = int(alike.argmax())
                if alike[likeliest] > alike[voices.index(voice)] + _ANY_DIFFERENCE:
                    moved[turn] = voices[likeliest]
        self._said_by |= moved
        return bool(moved)

    def _join_two(self) -> bool:
        sounds, names = self._sounds(), self._names
        alike = [
            (likeness, one, other)
            for one, other in itertools.combinations(sounds, 2)
            if not (one in names and other in names)
            and (likeness := float(sounds[one].direction @ sounds[other].direction)) >= self._entries.one_person
        ]
        if alike:
            _, one, other = max(alike)
            self._join(one, other)
        return bool(alike)

    def _join(self, one: int, other: int) -> int:
        names, seconds = self._names, dict.fromkeys((one, other), 0.0)
        for turn, voice in self._said_by.items():
            if voice in seconds:
                seconds[voice] += self._said[turn].seconds
        joins, into = sorted((one, other), key=lambda voice: (voice in names, seconds[voice], -voice))
        self._said_by = {turn: into if voice == joins else voice for turn, voice in self._said_by.items()}
        return into

    def name(self, turn: int, name: str, *, remember: bool) -> None:
        voice, text = self.who_said(turn), name.strip()
        if voice is None or not text:
            return
        person = self._who_is(voice, text)
        for other, given in self._names.items():
            if other != voice and _same(given.text, as_=text):
                voice, person = self._join(voice, other), person or given.person
        if remember:
            person = self._remember(voice, text, person)
        elif person is None:
            person = next((known for known, each in self._not_here().items() if _same(each.voice.name, as_=text)), None)
        for other, given in self._given_names.items():
            if given.person == person:
                self._given_names[other] = replace(given, person=None)
        how = _Named.TO_REMEMBER if remember else _Named.FOR_THE_SESSION
        self._given_names[voice] = _Name(text, how, turn, person)
        self._look_again()
        self._tell_changes()

    def _who_is(self, voice: int, text: str) -> VoiceId | None:
        given = self._given_names.get(voice)
        if given is None or given.person not in self._people:
            return None
        person, heard = self._people[given.person], self._sounds()[voice].heard
        is_another = person.met_before and not _same(text, as_=given.text) and heard.any()
        return None if is_another and likeness(person.sound, heard) < self._entries.surely_them else given.person

    def _remember(self, voice: int, text: str, person: VoiceId | None) -> VoiceId:
        called_so = [known for known, each in self._people.items() if _same(each.voice.name, as_=text)]
        if person is not None and (person in called_so or not called_so):
            self._people[person] = _renamed(self._people[person], name=text)
            return person
        if person is not None:
            del self._people[person]
        if called_so:
            self._people[called_so[0]] = _renamed(self._people[called_so[0]], name=text)
            return called_so[0]
        new = VoiceId(uuid.uuid4().hex)
        heard = next(said for turn, said in self._said.items() if self.who_said(turn) == voice)
        self._people[new] = _Person(EnrolledVoice(new, text, tuple(heard.direction.tolist())), met_before=False)
        return new

    def changed_elsewhere(self, voice_id: VoiceId, voice: EnrolledVoice | None) -> None:
        was = self._people.pop(voice_id, None)
        if voice is None:
            self._told_people.pop(voice_id, None)
        else:
            self._told_people[voice_id] = voice
            if was is not None:
                self._people[voice_id] = replace(was, voice=voice)
                self._given_names |= {
                    number: replace(name, text=voice.name)
                    for number, name in self._given_names.items()
                    if name.person == voice_id and _same(name.text, as_=was.voice.name)
                }
        self._tell_changes()

    def _tell_changes(self) -> None:
        names = {voice: name.text for voice, name in self._names.items()}
        said_by = {turn: self.who_said(turn) for turn in self._said}
        people = {known: self._as_now_heard(person) for known, person in self._people.items()}
        told_names, told_said_by, told_people = self._told_names, self._told_said_by, self._told_people
        self._told_names, self._told_said_by, self._told_people = {**told_names, **names}, said_by, people
        self._tell(
            VoicesChanged(
                {voice: name for voice, name in names.items() if told_names.get(voice) != name},
                {turn: voice for turn, voice in said_by.items() if told_said_by.get(turn) != voice},
                tuple(voice for known, voice in people.items() if told_people.get(known) != voice),
                tuple(known for known in told_people if known not in people),
            )
        )

    def _as_now_heard(self, person: _Person) -> EnrolledVoice:
        for voice, name in self._names.items():
            if name.person == person.voice.id and name.how is not _Named.FOR_THE_SESSION:
                sound = self._sounds().get(voice)
                if sound is None or not sound.seconds:
                    continue
                surely_them = sound.seconds >= self._entries.telling_seconds and (
                    likeness(sound.heard, person.sound) >= self._entries.surely_them
                )
                if name.how is _Named.TO_REMEMBER or surely_them:
                    start = _direction(person.sound) if person.met_before else np.zeros_like(sound.heard)
                    return replace(person.voice, voiceprint=tuple(_direction(start + _direction(sound.heard)).tolist()))
        return person.voice


def likeness(one: Sequence[float] | _Vector, other: Sequence[float] | _Vector) -> float:
    return float(_direction(np.asarray(one)) @ _direction(np.asarray(other)))


def _direction(vector: _Vector) -> _Vector:
    direction: _Vector = vector / max(float(np.linalg.norm(vector)), 1e-9)
    return direction


def _same(name: str, *, as_: str) -> bool:
    return name.strip().casefold() == as_.strip().casefold()


def _renamed(person: _Person, *, name: str) -> _Person:
    return replace(person, voice=replace(person.voice, name=name))
