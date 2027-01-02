import itertools
import math
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal, override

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
class _Turn:
    direction: _Vector
    seconds: float
    stands: Literal["live", "settled", "named"]
    voice: VoiceNumber | None

    @property
    def counts(self) -> bool:
        return self.stands != "live"

    @property
    def named(self) -> bool:
        return self.stands == "named"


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


class _TurnsSaid(Mapping[TurnId, _Turn]):
    def __init__(self) -> None:
        self._turns: dict[TurnId, _Turn] = {}

    @override
    def __getitem__(self, turn: TurnId) -> _Turn:
        return self._turns[turn]

    @override
    def __iter__(self) -> Iterator[TurnId]:
        return iter(self._turns)

    @override
    def __len__(self) -> int:
        return len(self._turns)

    def heard(self, turn: TurnId, now: _Turn) -> None:
        before = self._turns.get(turn)
        if before is None or not before.counts:
            self._turns[turn] = now
        elif now.counts:
            self._turns[turn] = replace(now, voice=before.voice, stands=before.stands)

    def gone(self, turn: TurnId) -> bool:
        if goes := (turn in self._turns and not self._turns[turn].named):
            del self._turns[turn]
        return goes

    def said_by(self, voice: VoiceNumber | None, turn: TurnId) -> None:
        self._turns[turn] = replace(self._turns[turn], voice=voice)

    def named(self, turn: TurnId) -> None:
        self._turns[turn] = replace(self._turns[turn], stands="named")


class Voices:
    def __init__(self, enrolled: Sequence[EnrolledVoice], *, tell: Callable[[WhoIsWho], None]) -> None:
        self._tell = tell
        self._turns = _TurnsSaid()
        self._names: dict[VoiceNumber, _Remembered | _NamedForNow] = {}
        self._people = {voice.id: _Person(voice, direction(np.array(voice.voiceprint))) for voice in enrolled}
        self._numbers = map(VoiceNumber, itertools.count(1))

    def who_said(self, turn: TurnId) -> VoiceNumber | None:
        return self._turns[turn].voice if turn in self._turns else None

    def heard(self, turn: TurnId, voiceprint: Sequence[float], seconds: float, *, settled: bool) -> None:
        now = _Turn(
            direction(np.array(voiceprint)), max(seconds, _LEAST_SECONDS), "settled" if settled else "live", None
        )
        self._turns.heard(turn, now)
        if settled and not self._turns[turn].named:
            self._settle(turn)
        self._look_again()

    def gone(self, turn: TurnId) -> None:
        if self._turns.gone(turn):
            self._look_again()

    def _settle(self, turn: TurnId) -> None:
        was = self._turns[turn].voice
        self._turns.said_by(None, turn)
        said = self._turns[turn]
        likeliest = self._likeliest(said, lambda known_seconds: self._needed(said, known_seconds))
        if likeliest is not None:
            self._turns.said_by(self._here(likeliest), turn)
        else:
            is_free = was is not None and was not in self._sounds() and was not in self._names
            self._turns.said_by(was if is_free else self._new(), turn)

    def _look_again(self) -> None:
        while self._move_turns() or self._join_two():
            pass
        for turn, said in list(self._turns.items()):
            if not said.counts:
                likeliest = self._likeliest(said, lambda _known_seconds: ONE_PERSON)
                self._turns.said_by(None if likeliest is None else self._here(likeliest), turn)
        self._tell_all()

    def _likeliest(self, said: _Turn, needed: Callable[[float], float]) -> VoiceNumber | VoiceId | None:
        sounds = self._sounds()
        alike: list[tuple[float, VoiceNumber | VoiceId]] = [
            (likeness, voice)
            for voice, sound in sounds.items()
            if (likeness := float(sound.direction @ said.direction)) >= needed(sound.known_seconds)
        ]
        alike += [
            (likeness, known)
            for known, person in self._not_among(sounds).items()
            if (likeness := float(person.direction @ said.direction)) >= ONE_PERSON
        ]
        return max(alike, key=lambda each: each[0], default=(0.0, None))[1]

    def _needed(self, said: _Turn, known_seconds: float) -> float:
        if said.seconds < _LITTLE_SECONDS:
            return -math.inf
        return self._needed_from(min(said.seconds, known_seconds))

    def _needed_from(self, seconds: float) -> float:
        return ONE_PERSON if seconds >= _TELLING_SECONDS else _LIKE_NOBODY

    def _here(self, who: VoiceNumber | VoiceId) -> VoiceNumber:
        if isinstance(who, int):
            return who
        for voice, name in self._names.items():
            if who in name.people:
                return voice
        voice = self._new()
        self._recognise(voice, who)
        return voice

    def _recognise(self, voice: VoiceNumber, known: VoiceId) -> None:
        self._let_go_of(known)
        self._names[voice] = _Remembered(known)

    def _new(self) -> VoiceNumber:
        return next(self._numbers)

    def _not_among(self, voices: Iterable[VoiceNumber]) -> dict[VoiceId, _Person]:
        here = {person for voice in voices if voice in self._names for person in self._names[voice].people}
        return {known: person for known, person in self._people.items() if known not in here}

    def _sounds(self) -> dict[VoiceNumber, _Sound]:
        return self._sounds_of(self._turns.values())

    def _sounds_of(self, turns: Iterable[_Turn]) -> dict[VoiceNumber, _Sound]:
        by_voice: dict[VoiceNumber, list[_Turn]] = {}
        for turn in turns:
            if turn.counts and turn.voice is not None:
                by_voice.setdefault(turn.voice, []).append(turn)
        return {voice: self._sound(voice, turns) for voice, turns in by_voice.items()}

    def _sound(self, voice: VoiceNumber, turns: Sequence[_Turn]) -> _Sound:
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
                self._turns.said_by(list(sounds)[likeliest], number)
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
                self._turns.said_by(into, turn)
        return into

    def name(self, turn: TurnId, name: str, *, remember: bool) -> None:
        voice, text = self.who_said(turn), name.strip()
        if voice is None or not text:
            return
        as_heard = self._as_now_heard()
        if not self._speaks_for_all(turn, voice=voice, text=text):
            voice = self._new()
            self._turns.said_by(voice, turn)
        self._turns.named(turn)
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
                self._people[person] = replace(self._people[person], voice=as_heard[person])
            self._names[voice] = _NamedForNow(text, people)
        self._look_again()

    def _text(self, name: _Remembered | _NamedForNow) -> str:
        return self._people[name.person].voice.name if isinstance(name, _Remembered) else name.text

    def _is_called(self, voice: VoiceNumber, text: str) -> bool:
        return voice in self._names and _same(self._text(self._names[voice]), as_=text)

    def _speaks_for_all(self, turn: TurnId, *, voice: VoiceNumber, text: str) -> bool:
        said = self._turns[turn]
        others = self._sounds_of(each for number, each in self._turns.items() if number != turn).get(voice)
        if others is None:
            return True
        alike = likeness(others.heard, said.direction)
        if voice not in self._names:
            return alike >= self._needed_from(min(said.seconds, others.seconds))
        named = {number for number, each in self._turns.items() if each.named and each.voice == voice}
        if self._is_called(voice, text) or named == {turn}:
            return True
        return said.seconds >= _TELLING_SECONDS and alike >= _SURELY_THEM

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
                others = tuple(other for other in name.people if other != person)
                self._names[voice] = _NamedForNow(self._text(name), others)

    def _forget(self, person: VoiceId) -> None:
        self._let_go_of(person)
        self._people.pop(person, None)

    def _likeliest_called(self, text: str, people: Sequence[VoiceId]) -> tuple[VoiceId, ...]:
        called_so = [known for known, person in self._people.items() if _same(person.voice.name, as_=text)]
        return (*(person for person in people if person in called_so), *called_so, *people)[:1]

    def _remember(self, turn: TurnId, name: str, people: Sequence[VoiceId]) -> VoiceId:
        match self._likeliest_called(name, people):
            case (them,):
                pass
            case _:
                them = VoiceId(uuid.uuid4().hex)
                voiceprint = tuple(self._turns[turn].direction.tolist())
                self._people[them] = _Person(EnrolledVoice(them, name, voiceprint), None)
        for person in {*people} - {them}:
            if not _same(self._people[person].voice.name, as_=name):
                self._forget(person)
        was = self._people[them]
        self._people[them] = replace(was, voice=replace(was.voice, name=name))
        return them

    def changed_elsewhere(self, voice_id: VoiceId, voice: EnrolledVoice | None) -> None:
        if voice is None:
            self._forget(voice_id)
        elif voice_id in self._people:
            self._people[voice_id] = replace(self._people[voice_id], voice=voice)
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
            known, heard, met_as = name.person, direction(sound.heard), self._people[name.person].met_as
            tells = sound.seconds >= _TELLING_SECONDS
            if met_as is None:
                now[known] = _sounding(now[known], heard)
            elif voice in named or (tells and likeness(heard, met_as) >= _SURELY_THEM):
                now[known] = _sounding(now[known], met_as + heard)
        return now


def _sounding(voice: EnrolledVoice, like: _Vector) -> EnrolledVoice:
    return replace(voice, voiceprint=tuple(direction(like).tolist()))


def _same(name: str, *, as_: str) -> bool:
    return name.casefold() == as_.casefold()
