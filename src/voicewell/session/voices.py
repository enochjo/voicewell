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
    def direction(self) -> _Vector:
        return _direction(np.array(self.voice.voiceprint))


@dataclass(frozen=True)
class _Name:
    text: str
    given_to: frozenset[int]
    person: VoiceId | None
    learns: bool


class Voices:
    def __init__(self, entries: VoiceEntries, *, tell: Callable[[VoicesChanged], None]) -> None:
        self._entries = entries
        self._tell = tell
        self._said: dict[int, _Said] = {}
        self._said_by: dict[int, int] = {}
        self._still_said: dict[int, _Said] = {}
        self._guesses: dict[int, int] = {}
        self._given_names: dict[int, _Name] = {}
        self._people: dict[VoiceId, _Person] = {}
        self._made = 0
        self._told_names: Mapping[int, str] = {}
        self._told_said_by: Mapping[int, int | None] = {}
        self._told_people: dict[VoiceId, EnrolledVoice] = {}

    def enroll(self, voices: Sequence[EnrolledVoice]) -> None:
        self._people = {voice.id: _Person(voice, met_before=True) for voice in voices}
        self._told_people = {voice.id: voice for voice in voices}

    @property
    def names(self) -> Mapping[int, str]:
        return {voice: name.text for voice, name in self._names.items()}

    def who_said(self, turn: int) -> int | None:
        return self._said_by.get(turn, self._guesses.get(turn))

    def heard(self, turn: int, voiceprint: Sequence[float], seconds: float, *, settled: bool) -> None:
        said = _Said(_direction(np.array(voiceprint)), max(seconds, _LEAST_SECONDS))
        if settled:
            self._still_said.pop(turn, None)
            self._said[turn] = said
            if not any(turn in name.given_to for name in self._given_names.values()):
                self._settle(turn)
        elif turn not in self._said:
            self._still_said[turn] = said
        self._look_again()

    def gone(self, turn: int) -> None:
        for kept in (self._said, self._said_by, self._still_said):
            kept.pop(turn, None)
        self._look_again()

    def _look_again(self) -> None:
        while self._move_turns() or self._join_two():
            pass
        self._guesses = {}
        for turn, said in self._still_said.items():
            likeliest = self._likeliest(said, lambda _known_seconds: self._entries.one_person)
            if likeliest is not None:
                self._guesses[turn] = self._here(likeliest)
        self._tell_changes()

    def _settle(self, turn: int) -> None:
        said, was = self._said[turn], self._said_by.pop(turn, None)
        likeliest = self._likeliest(said, lambda known_seconds: self._needed(said, known_seconds))
        if likeliest is not None:
            self._said_by[turn] = self._here(likeliest)
        elif was is not None and was not in self._said_by.values() and was not in self._given_names:
            self._said_by[turn] = was
        else:
            self._said_by[turn] = self._new()

    def _likeliest(self, said: _Said, needed: Callable[[float], float]) -> int | VoiceId | None:
        alike: list[tuple[float, int | VoiceId]] = [
            (likeness, voice)
            for voice, sound in self._sounds().items()
            if (likeness := float(sound.direction @ said.direction)) >= needed(sound.known_seconds)
        ]
        alike += [
            (likeness, known)
            for known, person in self._not_here().items()
            if (likeness := float(person.direction @ said.direction)) >= self._entries.one_person
        ]
        return max(alike, key=lambda each: each[0], default=(0.0, None))[1]

    def _needed(self, said: _Said, known_seconds: float) -> float:
        if said.seconds < self._entries.little_seconds:
            return 0.0
        return self._needed_from(min(said.seconds, known_seconds))

    def _needed_from(self, seconds: float) -> float:
        return self._entries.one_person if seconds >= self._entries.telling_seconds else self._entries.like_nobody

    def _here(self, who: int | VoiceId) -> int:
        if isinstance(who, int):
            return who
        voice = next((voice for voice, name in self._given_names.items() if name.person == who), None) or self._new()
        self._recognise(voice, who)
        return voice

    def _recognise(self, voice: int, known: VoiceId) -> None:
        self._given_names[voice] = _Name(self._people[known].voice.name, frozenset(), known, learns=True)

    def _new(self) -> int:
        self._made += 1
        return self._made

    @property
    def _names(self) -> dict[int, _Name]:
        here = {*self._said_by.values(), *self._guesses.values()}
        return {voice: name for voice, name in self._given_names.items() if voice in here}

    def _not_here(self) -> dict[VoiceId, _Person]:
        here = set(self._said_by.values())
        held = {name.person for voice, name in self._given_names.items() if voice in here}
        return {known: person for known, person in self._people.items() if known not in held}

    def _sounds(self) -> dict[int, _Sound]:
        return self._sounds_from(self._said_by)

    def _sounds_from(self, said_by: Mapping[int, int]) -> dict[int, _Sound]:
        sounds: dict[int, _Sound] = {}
        for turn, voice in said_by.items():
            said = self._said[turn]
            before = sounds.get(voice) or self._as_remembered(voice, like=said.direction)
            heard = before.heard + said.seconds * said.direction
            sounds[voice] = replace(before, heard=heard, seconds=before.seconds + said.seconds)
        return sounds

    def _as_remembered(self, voice: int, *, like: _Vector) -> _Sound:
        nothing, name = np.zeros_like(like), self._given_names.get(voice)
        person = None if name is None or name.person is None else self._people[name.person]
        known = person is not None and person.met_before
        return _Sound(_REMEMBERED_COUNTS_AS_SECONDS * person.direction if person and known else nothing, nothing, 0.0)

    def _move_turns(self) -> bool:
        sounds = self._sounds()
        stay = frozenset[int]().union(*(name.given_to for name in self._given_names.values()))
        voices, directions = list(sounds), np.array([sound.direction for sound in sounds.values()])
        moved = {}
        for turn, voice in self._said_by.items():
            said = self._said[turn]
            if turn not in stay and sounds[voice].known_seconds > said.seconds + _ANY_DIFFERENCE:
                alike = directions @ said.direction
                likeliest = int(alike.argmax())
                if alike[likeliest] > alike[voices.index(voice)] + _ANY_DIFFERENCE:
                    moved[turn] = voices[likeliest]
        self._said_by |= moved
        return bool(moved)

    def _join_two(self) -> bool:
        sounds, names = self._sounds(), self._names
        alike: list[tuple[float, int, int | VoiceId]] = [
            (likeness, one, other)
            for one, other in itertools.combinations(sounds, 2)
            if not (one in names and other in names)
            and (likeness := float(sounds[one].direction @ sounds[other].direction)) >= self._entries.one_person
        ]
        alike += [
            (likeness, voice, known)
            for (voice, sound), (known, person) in itertools.product(sounds.items(), self._not_here().items())
            if voice not in names
            and (likeness := float(sound.direction @ person.direction)) >= self._entries.one_person
        ]
        if not alike:
            return False
        _, voice, who = max(alike, key=lambda each: each[0])
        if isinstance(who, int):
            self._join(voice, who)
        else:
            self._let_go_of(who)
            self._recognise(voice, who)
        return True

    def _join(self, one: int, other: int) -> int:
        names, sounds = self._names, self._sounds()
        joins, into = sorted((one, other), key=lambda voice: (voice in names, sounds[voice].seconds, -voice))
        self._said_by = {turn: into if voice == joins else voice for turn, voice in self._said_by.items()}
        return into

    def name(self, turn: int, name: str, *, remember: bool) -> None:
        voice, text = self.who_said(turn), name.strip()
        if voice is None or not text:
            return
        if turn in self._still_said:
            self._said[turn], self._said_by[turn] = self._still_said.pop(turn), voice
        remembered = {known: self._as_now_heard(person) for known, person in self._people.items()}
        if not self._speaks_for_all(turn, voice=voice, text=text):
            voice = self._moves_out(turn)
        was = self._given_names.get(voice)
        given = _Name(text, frozenset({turn}), None, learns=remember)
        if was is not None:
            given = replace(
                given, given_to=given.given_to | was.given_to, person=self._still_them(voice, was, text=text)
            )
        given = self._with_all_called_so(voice, given)
        person = given.person or self._not_here_but_called(text)
        if remember:
            person = self._remember(turn, text, given.person)
        elif given.person is not None:
            self._people[given.person] = replace(self._people[given.person], voice=remembered[given.person])
        if person is not None:
            self._let_go_of(person)
        self._given_names[self._said_by[turn]] = replace(given, person=person)
        self._look_again()

    def _with_all_called_so(self, voice: int, given: _Name) -> _Name:
        for other, name in self._names.items():
            if other != voice and other in self._said_by.values() and _same(name.text, as_=given.text):
                voice = self._join(voice, other)
                given = replace(given, given_to=given.given_to | name.given_to, person=given.person or name.person)
                self._given_names[other] = replace(name, given_to=frozenset())
        return given

    def _not_here_but_called(self, text: str) -> VoiceId | None:
        return next((known for known, each in self._not_here().items() if _same(each.voice.name, as_=text)), None)

    def _speaks_for_all(self, turn: int, *, voice: int, text: str) -> bool:
        said, was = self._said[turn], self._given_names.get(voice)
        others = self._sounds_from({one: by for one, by in self._said_by.items() if one != turn}).get(voice)
        if others is None:
            return True
        alike = likeness(others.heard, said.direction)
        if was is None:
            return alike >= self._needed_from(min(said.seconds, others.seconds))
        if _same(was.text, as_=text) or was.given_to == {turn}:
            return True
        return said.seconds >= self._entries.telling_seconds and alike >= self._entries.surely_them

    def _moves_out(self, turn: int) -> int:
        self._given_names = {
            voice: replace(name, given_to=name.given_to - {turn}) for voice, name in self._given_names.items()
        }
        voice = self._said_by[turn] = self._new()
        return voice

    def _still_them(self, voice: int, was: _Name, *, text: str) -> VoiceId | None:
        if was.person is None or _same(was.text, as_=text) or not self._people[was.person].met_before:
            return was.person
        alike = likeness(self._sounds()[voice].heard, self._people[was.person].direction)
        return was.person if alike >= self._entries.surely_them else None

    def _let_go_of(self, person: VoiceId) -> None:
        self._given_names |= {
            voice: replace(name, person=None, learns=False)
            for voice, name in self._given_names.items()
            if name.person == person
        }

    def _remember(self, turn: int, text: str, person: VoiceId | None) -> VoiceId:
        called_so = [known for known, each in self._people.items() if _same(each.voice.name, as_=text)]
        if person is None and not called_so:
            person = VoiceId(uuid.uuid4().hex)
            voiceprint = tuple(self._said[turn].direction.tolist())
            self._people[person] = _Person(EnrolledVoice(person, text, voiceprint), met_before=False)
        elif person is None or (called_so and person not in called_so):
            if person is not None:
                self._let_go_of(person)
                del self._people[person]
            person = called_so[0]
        was = self._people[person]
        self._people[person] = replace(was, voice=replace(was.voice, name=text))
        return person

    def changed_elsewhere(self, voice_id: VoiceId, voice: EnrolledVoice | None) -> None:
        was = self._people.get(voice_id)
        if voice is None:
            self._told_people.pop(voice_id, None)
            self._let_go_of(voice_id)
            self._people.pop(voice_id, None)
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
        names, said_by = self.names, {turn: self.who_said(turn) for turn in (*self._said, *self._still_said)}
        people = {known: self._as_now_heard(person) for known, person in self._people.items()}
        told_names, told_said_by, told_people = self._told_names, self._told_said_by, self._told_people
        self._told_names, self._told_said_by, self._told_people = {**told_names, **names}, said_by, people
        self._tell(
            VoicesChanged(
                {voice: name for voice, name in names.items() if told_names.get(voice) != name},
                {turn: said_by[turn] for turn, voice in told_said_by.items() if said_by.get(turn, voice) != voice},
                tuple(voice for known, voice in people.items() if told_people.get(known) != voice),
                tuple(known for known in told_people if known not in people),
            )
        )

    def _as_now_heard(self, person: _Person) -> EnrolledVoice:
        sounds = self._sounds()
        for voice, name in self._given_names.items():
            if name.person == person.voice.id and name.learns and voice in sounds:
                heard = _direction(sounds[voice].heard)
                surely_them = (
                    sounds[voice].seconds >= self._entries.telling_seconds
                    and likeness(heard, person.direction) >= self._entries.surely_them
                )
                if name.given_to or surely_them:
                    now = _direction(person.direction + heard) if person.met_before else heard
                    return replace(person.voice, voiceprint=tuple(now.tolist()))
        return person.voice


def likeness(one: Sequence[float] | _Vector, other: Sequence[float] | _Vector) -> float:
    return float(_direction(np.asarray(one)) @ _direction(np.asarray(other)))


def _direction(vector: _Vector) -> _Vector:
    direction: _Vector = vector / max(float(np.linalg.norm(vector)), 1e-9)
    return direction


def _same(name: str, *, as_: str) -> bool:
    return name.strip().casefold() == as_.strip().casefold()
