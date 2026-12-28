import itertools
import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

import numpy as np
import numpy.typing as npt

from voicewell.shared.desk_link import EnrolledVoice, VoiceId

__all__ = ["Voices", "WhoIsWho", "sound_like_one_person"]

_ONE_PERSON = 0.5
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
    said: Mapping[int, int | None]
    names: Mapping[int, str]
    remembered: Mapping[VoiceId, EnrolledVoice]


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

    @property
    def direction(self) -> _Vector:
        return _direction(np.array(self.voice.voiceprint)) if self.met_as is None else self.met_as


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


class Voices:
    def __init__(self, *, tell: Callable[[WhoIsWho], None]) -> None:
        self._tell = tell
        self._turns: dict[int, _Turn] = {}
        self._names: dict[int, _Remembered | _NamedForNow] = {}
        self._people: dict[VoiceId, _Person] = {}
        self._numbers = itertools.count(1)

    def enroll(self, voices: Sequence[EnrolledVoice]) -> None:
        self._people = {voice.id: _Person(voice, _direction(np.array(voice.voiceprint))) for voice in voices}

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
                likeliest = self._likeliest(said, lambda _known_seconds: _ONE_PERSON)
                self._say(turn, voice=None if likeliest is None else self._here(likeliest))
        self._tell_all()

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
            if (likeness := float(person.direction @ said.direction)) >= _ONE_PERSON
        ]
        return max(alike, key=lambda each: each[0], default=(0.0, None))[1]

    def _needed(self, said: _Turn, known_seconds: float) -> float:
        if said.seconds < _LITTLE_SECONDS:
            return 0.0
        return self._needed_from(min(said.seconds, known_seconds))

    def _needed_from(self, seconds: float) -> float:
        return _ONE_PERSON if seconds >= _TELLING_SECONDS else _LIKE_NOBODY

    def _here(self, who: int | VoiceId) -> int:
        if isinstance(who, int):
            return who
        for voice, name in self._names.items():
            if who in name.people:
                return voice
        voice = self._new()
        self._recognise(voice, who)
        return voice

    def _recognise(self, voice: int, known: VoiceId) -> None:
        self._let_go_of(known)
        self._names[voice] = _Remembered(known)

    def _new(self) -> int:
        return next(self._numbers)

    def _not_among(self, voices: Iterable[int]) -> dict[VoiceId, _Person]:
        here = {person for voice in voices if voice in self._names for person in self._names[voice].people}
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
        people = self._names[voice].people if voice in self._names else ()
        met_as = [met_as for person in people if (met_as := self._people[person].met_as) is not None]
        remembered: _Vector = _REMEMBERED_COUNTS_AS_SECONDS * np.sum([np.zeros_like(heard), *met_as], axis=0)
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
            and (likeness := float(sounds[one].direction @ sounds[other].direction)) >= _ONE_PERSON
        ]
        alike += [
            (likeness, voice, known)
            for (voice, sound), (known, person) in itertools.product(sounds.items(), self._not_among(sounds).items())
            if voice not in self._names and (likeness := float(sound.direction @ person.direction)) >= _ONE_PERSON
        ]
        if not alike:
            return False
        _, voice, who = max(alike, key=lambda each: each[0])
        if isinstance(who, int):
            self._join(voice, who)
        else:
            self._recognise(voice, who)
        return True

    def _join(self, one: int, other: int) -> int:
        sounds = self._sounds()
        joins, into = sorted((one, other), key=lambda voice: (voice in self._names, sounds[voice].seconds, -voice))
        for turn, said in list(self._turns.items()):
            if said.voice == joins:
                self._say(turn, voice=into)
        return into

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
        people = self._still_them(voice, text=text)
        here = [other for other in self._sounds() if self._is_called(other, text)]
        for other in here:
            people = (*self._names[other].people, *people)
            if other != voice:
                voice = self._join(voice, other)
        called_so = [known for known, person in self._people.items() if _same(person.voice.name, as_=text)]
        them = next((each for each in (*people, *called_so) if each in called_so), next(iter(people), None))
        if remember:
            for person in people:
                if person not in (them, *called_so):
                    self._forget(person)
            self._recognise(voice, self._remember(turn, text, them))
        else:
            everyone = tuple(dict.fromkeys(person for person in (*people, them) if person is not None))
            for person in everyone:
                self._let_go_of(person)
                self._people[person] = replace(self._people[person], voice=as_heard[person])
            self._names[voice] = _NamedForNow(text, everyone)
        self._look_again()

    def _text(self, name: _Remembered | _NamedForNow) -> str:
        return self._people[name.person].voice.name if isinstance(name, _Remembered) else name.text

    def _is_called(self, voice: int, text: str) -> bool:
        return voice in self._names and _same(self._text(self._names[voice]), as_=text)

    def _speaks_for_all(self, turn: int, *, voice: int, text: str) -> bool:
        said = self._turns[turn]
        others = self._sounds_of(each for number, each in self._turns.items() if number != turn).get(voice)
        if others is None:
            return True
        alike = _likeness(others.heard, said.direction)
        if voice not in self._names:
            return alike >= self._needed_from(min(said.seconds, others.seconds))
        named = {number for number, each in self._turns.items() if each.named and each.voice == voice}
        if self._is_called(voice, text) or named == {turn}:
            return True
        return said.seconds >= _TELLING_SECONDS and alike >= _SURELY_THEM

    def _still_them(self, voice: int, *, text: str) -> tuple[VoiceId, ...]:
        if voice not in self._names:
            return ()
        heard = self._sounds()[voice].heard
        return tuple(
            person
            for person in self._names[voice].people
            if self._is_called(voice, text)
            or (met_as := self._people[person].met_as) is None
            or _likeness(heard, met_as) >= _SURELY_THEM
        )

    def _let_go_of(self, person: VoiceId) -> None:
        for voice, name in list(self._names.items()):
            if person in name.people:
                others = tuple(other for other in name.people if other != person)
                self._names[voice] = _NamedForNow(self._text(name), others)

    def _forget(self, person: VoiceId) -> None:
        self._let_go_of(person)
        self._people.pop(person, None)

    def _remember(self, turn: int, name: str, them: VoiceId | None) -> VoiceId:
        if them is None:
            them = VoiceId(uuid.uuid4().hex)
            voiceprint = tuple(self._turns[turn].direction.tolist())
            self._people[them] = _Person(EnrolledVoice(them, name, voiceprint), None)
        was = self._people[them]
        self._people[them] = replace(was, voice=replace(was.voice, name=name))
        return them

    def changed_elsewhere(self, voice_id: VoiceId, voice: EnrolledVoice | None) -> None:
        if voice is None:
            self._forget(voice_id)
        elif voice_id in self._people:
            met_as = self._people[voice_id].met_as
            if met_as is not None and voice.voiceprint != self._as_now_heard()[voice_id].voiceprint:
                met_as = _direction(np.array(voice.voiceprint))
            self._people[voice_id] = _Person(voice, met_as)
        self._tell_all()

    def _tell_all(self) -> None:
        said = {turn: each.voice for turn, each in self._turns.items()}
        here = set(said.values())
        names = {voice: self._text(name) for voice, name in self._names.items() if voice in here}
        self._tell(WhoIsWho(said, names, self._as_now_heard()))

    def _as_now_heard(self) -> dict[VoiceId, EnrolledVoice]:
        now = {known: person.voice for known, person in self._people.items()}
        named = {turn.voice for turn in self._turns.values() if turn.named}
        for voice, sound in self._sounds().items():
            name = self._names.get(voice)
            if not isinstance(name, _Remembered):
                continue
            known, heard, met_as = name.person, _direction(sound.heard), self._people[name.person].met_as
            tells = sound.seconds >= _TELLING_SECONDS
            if met_as is None:
                now[known] = _sounding(now[known], heard)
            elif voice in named or (tells and _likeness(heard, met_as) >= _SURELY_THEM):
                now[known] = _sounding(now[known], met_as + heard)
        return now


def sound_like_one_person(one: Sequence[float], other: Sequence[float]) -> bool:
    return _likeness(one, other) >= _ONE_PERSON


def _likeness(one: Sequence[float] | _Vector, other: Sequence[float] | _Vector) -> float:
    return float(_direction(np.asarray(one)) @ _direction(np.asarray(other)))


def _direction(vector: _Vector) -> _Vector:
    direction: _Vector = vector / max(float(np.linalg.norm(vector)), 1e-9)
    return direction


def _sounding(voice: EnrolledVoice, like: _Vector) -> EnrolledVoice:
    return replace(voice, voiceprint=tuple(_direction(like).tolist()))


def _same(name: str, *, as_: str) -> bool:
    return name.casefold() == as_.casefold()
