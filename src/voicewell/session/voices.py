import itertools
import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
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
class _Turn:
    direction: _Vector
    seconds: float
    counts: bool
    voice: int | None
    named: bool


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
    met_as: _Vector | None
    learns: bool

    @property
    def direction(self) -> _Vector:
        return _direction(np.array(self.voice.voiceprint)) if self.met_as is None else self.met_as


@dataclass(frozen=True)
class _Name:
    text: str
    person: VoiceId | None


class Voices:
    def __init__(self, entries: VoiceEntries, *, tell: Callable[[VoicesChanged], None]) -> None:
        self._entries = entries
        self._tell = tell
        self._turns: dict[int, _Turn] = {}
        self._names: dict[int, _Name] = {}
        self._people: dict[VoiceId, _Person] = {}
        self._made = 0
        self._told_names: Mapping[int, str] = {}
        self._told_voices: Mapping[int, int | None] = {}
        self._told_people: dict[VoiceId, EnrolledVoice] = {}

    @property
    def names(self) -> Mapping[int, str]:
        return self._told_names

    def enroll(self, voices: Sequence[EnrolledVoice]) -> None:
        self._people = {
            voice.id: _Person(voice, _direction(np.array(voice.voiceprint)), learns=True) for voice in voices
        }
        self._told_people = {voice.id: voice for voice in voices}

    def who_said(self, turn: int) -> int | None:
        return self._turns[turn].voice if turn in self._turns else None

    def heard(self, turn: int, voiceprint: Sequence[float], seconds: float, *, settled: bool) -> None:
        now = _Turn(_direction(np.array(voiceprint)), max(seconds, _LEAST_SECONDS), settled, None, named=False)
        before = self._turns.get(turn)
        if before is None or not before.counts:
            self._turns[turn] = now
        elif settled:
            self._turns[turn] = replace(now, voice=before.voice, named=before.named)
        if settled and not self._turns[turn].named:
            self._settle(turn)
        self._look_again()

    def gone(self, turn: int) -> None:
        if turn in self._turns and not self._turns[turn].counts:
            del self._turns[turn]
            self._look_again()

    def _settle(self, turn: int) -> None:
        was = self._turns[turn].voice
        self._say(turn, voice=None)
        said = self._turns[turn]
        likeliest = self._likeliest(said, lambda known_seconds: self._needed(said, known_seconds))
        if likeliest is not None:
            self._say(turn, voice=self._here(likeliest))
        else:
            is_free = was is not None and was not in self._sounds() and was not in self._names
            self._say(turn, voice=was if is_free else self._new())

    def _say(self, turn: int, *, voice: int | None) -> None:
        self._turns[turn] = replace(self._turns[turn], voice=voice)

    def _look_again(self) -> None:
        while self._move_turns() or self._join_two():
            pass
        for turn, said in list(self._turns.items()):
            if not said.counts:
                likeliest = self._likeliest(said, lambda _known_seconds: self._entries.one_person)
                self._say(turn, voice=None if likeliest is None else self._here(likeliest))
        self._tell_changes()

    def _likeliest(self, said: _Turn, needed: Callable[[float], float]) -> int | VoiceId | None:
        sounds = self._sounds()
        alike: list[tuple[float, int | VoiceId]] = [
            (likeness, voice)
            for voice, sound in sounds.items()
            if (likeness := float(sound.direction @ said.direction)) >= needed(sound.known_seconds)
        ]
        alike += [
            (likeness, known)
            for known, person in self._not_among(sounds).items()
            if (likeness := float(person.direction @ said.direction)) >= self._entries.one_person
        ]
        return max(alike, key=lambda each: each[0], default=(0.0, None))[1]

    def _needed(self, said: _Turn, known_seconds: float) -> float:
        if said.seconds < self._entries.little_seconds:
            return 0.0
        return self._needed_from(min(said.seconds, known_seconds))

    def _needed_from(self, seconds: float) -> float:
        return self._entries.one_person if seconds >= self._entries.telling_seconds else self._entries.like_nobody

    def _here(self, who: int | VoiceId) -> int:
        if isinstance(who, int):
            return who
        for voice, name in self._names.items():
            if name.person == who:
                return voice
        voice = self._new()
        self._recognise(voice, who)
        return voice

    def _recognise(self, voice: int, known: VoiceId) -> None:
        self._let_go_of(known)
        self._people[known] = replace(self._people[known], learns=True)
        self._names[voice] = _Name(self._people[known].voice.name, known)

    def _new(self) -> int:
        self._made += 1
        return self._made

    def _not_among(self, voices: Iterable[int]) -> dict[VoiceId, _Person]:
        here = {self._names[voice].person for voice in voices if voice in self._names}
        return {known: person for known, person in self._people.items() if known not in here}

    def _sounds(self) -> dict[int, _Sound]:
        return self._sounds_of(self._turns.values())

    def _sounds_of(self, turns: Iterable[_Turn]) -> dict[int, _Sound]:
        by_voice: dict[int, list[_Turn]] = {}
        for turn in turns:
            if turn.counts and turn.voice is not None:
                by_voice.setdefault(turn.voice, []).append(turn)
        return {voice: self._sound(voice, turns) for voice, turns in by_voice.items()}

    def _sound(self, voice: int, turns: Sequence[_Turn]) -> _Sound:
        seconds = np.array([turn.seconds for turn in turns])
        heard: _Vector = seconds @ np.array([turn.direction for turn in turns])
        name = self._names.get(voice)
        met_as = None if name is None or name.person is None else self._people[name.person].met_as
        remembered = np.zeros_like(heard) if met_as is None else _REMEMBERED_COUNTS_AS_SECONDS * met_as
        return _Sound(remembered, heard, float(seconds.sum()))

    def _move_turns(self) -> bool:
        sounds = self._sounds()
        voices = {voice: place for place, voice in enumerate(sounds)}
        free = [
            (number, turn, turn.voice)
            for number, turn in self._turns.items()
            if turn.counts
            and turn.voice is not None
            and not turn.named
            and sounds[turn.voice].known_seconds > turn.seconds + _ANY_DIFFERENCE
        ]
        if not free:
            return False
        alike = np.array([turn.direction for _, turn, _ in free]) @ np.array([s.direction for s in sounds.values()]).T
        moved = False
        for (number, _, voice), likenesses in zip(free, alike, strict=True):
            likeliest = int(likenesses.argmax())
            if likenesses[likeliest] > likenesses[voices[voice]] + _ANY_DIFFERENCE:
                self._say(number, voice=list(sounds)[likeliest])
                moved = True
        return moved

    def _join_two(self) -> bool:
        sounds = self._sounds()
        alike: list[tuple[float, int, int | VoiceId]] = [
            (likeness, one, other)
            for one, other in itertools.combinations(sounds, 2)
            if not (one in self._names and other in self._names)
            and (likeness := float(sounds[one].direction @ sounds[other].direction)) >= self._entries.one_person
        ]
        alike += [
            (likeness, voice, known)
            for (voice, sound), (known, person) in itertools.product(sounds.items(), self._not_among(sounds).items())
            if voice not in self._names
            and (likeness := float(sound.direction @ person.direction)) >= self._entries.one_person
        ]
        if not alike:
            return False
        _, voice, who = max(alike, key=lambda each: each[0])
        if isinstance(who, int):
            self._join(voice, who)
        else:
            self._recognise(voice, who)
        return True

    def _join(self, one: int, other: int) -> None:
        sounds = self._sounds()
        joins, into = sorted((one, other), key=lambda voice: (voice in self._names, sounds[voice].seconds, -voice))
        for turn, said in list(self._turns.items()):
            if said.voice == joins:
                self._say(turn, voice=into)

    def name(self, turn: int, name: str, *, remember: bool) -> None:
        voice, text = self.who_said(turn), name.strip()
        if voice is None or not text:
            return
        as_heard = self._as_now_heard()
        self._turns[turn] = replace(self._turns[turn], counts=True)
        if not self._speaks_for_all(turn, voice=voice, text=text):
            voice = self._new()
            self._say(turn, voice=voice)
        self._turns[turn] = replace(self._turns[turn], named=True)
        still_them = self._still_them(voice, text=text)
        person = self._join_all_called(text, turn=turn) or still_them
        person = person or next(iter(self._called(text, self._not_among(self._sounds()))), None)
        if remember:
            person = self._remember(turn, text, person)
        elif person is not None:
            self._people[person] = replace(self._people[person], voice=as_heard[person], learns=False)
        if person is not None:
            self._let_go_of(person)
        self._names[self._voice_of(turn)] = _Name(text, person)
        self._look_again()

    def _voice_of(self, named: int) -> int:
        voice = self._turns[named].voice
        assert voice is not None, "whoever is named has a Voice"
        return voice

    def _speaks_for_all(self, turn: int, *, voice: int, text: str) -> bool:
        said, was = self._turns[turn], self._names.get(voice)
        others = self._sounds_of(each for number, each in self._turns.items() if number != turn).get(voice)
        if others is None:
            return True
        alike = likeness(others.heard, said.direction)
        if was is None:
            return alike >= self._needed_from(min(said.seconds, others.seconds))
        named = {number for number, each in self._turns.items() if each.named and each.voice == voice}
        if _same(was.text, as_=text) or named == {turn}:
            return True
        return said.seconds >= self._entries.telling_seconds and alike >= self._entries.surely_them

    def _still_them(self, voice: int, *, text: str) -> VoiceId | None:
        was = self._names.get(voice)
        if was is None or was.person is None:
            return None
        met_as = self._people[was.person].met_as
        if met_as is None or _same(was.text, as_=text):
            return was.person
        return was.person if likeness(self._sounds()[voice].heard, met_as) >= self._entries.surely_them else None

    def _join_all_called(self, text: str, *, turn: int) -> VoiceId | None:
        person = None
        for other in list(self._sounds()):
            if other in self._names and _same(self._names[other].text, as_=text):
                person = person or self._names[other].person
                if other != self._voice_of(turn):
                    self._join(self._voice_of(turn), other)
        return person

    @staticmethod
    def _called(text: str, people: Mapping[VoiceId, _Person]) -> list[VoiceId]:
        return [known for known, person in people.items() if _same(person.voice.name, as_=text)]

    def _let_go_of(self, person: VoiceId) -> None:
        self._names |= {
            voice: replace(name, person=None) for voice, name in self._names.items() if name.person == person
        }

    def _remember(self, turn: int, text: str, person: VoiceId | None) -> VoiceId:
        called_so = self._called(text, self._people)
        if person is None and not called_so:
            person = VoiceId(uuid.uuid4().hex)
            voiceprint = tuple(self._turns[turn].direction.tolist())
            self._people[person] = _Person(EnrolledVoice(person, text, voiceprint), None, learns=True)
        elif person is None or (called_so and person not in called_so):
            if person is not None:
                self._let_go_of(person)
                del self._people[person]
            person = called_so[0]
        was = self._people[person]
        self._people[person] = replace(was, voice=replace(was.voice, name=text), learns=True)
        return person

    def changed_elsewhere(self, voice_id: VoiceId, voice: EnrolledVoice | None) -> None:
        was, told = self._people.get(voice_id), self._told_people.pop(voice_id, None)
        if voice is None:
            self._let_go_of(voice_id)
            self._people.pop(voice_id, None)
        else:
            self._told_people[voice_id] = voice
            if was is not None:
                is_as_told = told is not None and told.voiceprint == voice.voiceprint
                met_as = was.met_as if is_as_told or was.met_as is None else _direction(np.array(voice.voiceprint))
                self._people[voice_id] = replace(was, voice=voice, met_as=met_as)
                self._names |= {
                    number: replace(name, text=voice.name)
                    for number, name in self._names.items()
                    if name.person == voice_id and _same(name.text, as_=was.voice.name)
                }
        self._tell_changes()

    def _tell_changes(self) -> None:
        here = {turn.voice for turn in self._turns.values()}
        names = {**self._told_names, **{voice: name.text for voice, name in self._names.items() if voice in here}}
        voices = {turn: said.voice for turn, said in self._turns.items()}
        people = self._as_now_heard()
        told_names, told_voices, told_people = self._told_names, self._told_voices, self._told_people
        self._told_names, self._told_voices, self._told_people = names, voices, people
        self._tell(
            VoicesChanged(
                {voice: name for voice, name in names.items() if told_names.get(voice) != name},
                {turn: voices[turn] for turn, voice in told_voices.items() if voices.get(turn, voice) != voice},
                tuple(voice for known, voice in people.items() if told_people.get(known) != voice),
                tuple(known for known in told_people if known not in people),
            )
        )

    def _as_now_heard(self) -> dict[VoiceId, EnrolledVoice]:
        now = {known: person.voice for known, person in self._people.items()}
        named = {turn.voice for turn in self._turns.values() if turn.named}
        for voice, sound in self._sounds().items():
            known = self._names[voice].person if voice in self._names else None
            if known is None or not self._people[known].learns:
                continue
            heard, met_as = _direction(sound.heard), self._people[known].met_as
            tells = sound.seconds >= self._entries.telling_seconds
            if met_as is None:
                now[known] = _sounding(now[known], heard)
            elif voice in named or (tells and likeness(heard, met_as) >= self._entries.surely_them):
                now[known] = _sounding(now[known], met_as + heard)
        return now


def likeness(one: Sequence[float] | _Vector, other: Sequence[float] | _Vector) -> float:
    return float(_direction(np.asarray(one)) @ _direction(np.asarray(other)))


def _direction(vector: _Vector) -> _Vector:
    direction: _Vector = vector / max(float(np.linalg.norm(vector)), 1e-9)
    return direction


def _sounding(voice: EnrolledVoice, like: _Vector) -> EnrolledVoice:
    return replace(voice, voiceprint=tuple(_direction(like).tolist()))


def _same(name: str, *, as_: str) -> bool:
    return name.strip().casefold() == as_.strip().casefold()
