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

_SEEDED_SECONDS = 10.0
_LEAST_SECONDS = 0.01

type _Vector = npt.NDArray[np.float64]


@dataclass(frozen=True)
class VoicesChanged:
    names: Mapping[int, str]
    moved: Mapping[int, int]
    keep: tuple[EnrolledVoice, ...]
    forget: tuple[VoiceId, ...]


@dataclass(frozen=True)
class _Said:
    direction: _Vector
    seconds: float


@dataclass(frozen=True)
class _Sound:
    enrolled: _Vector
    heard: _Vector
    seconds: float

    @property
    def direction(self) -> _Vector:
        return _direction(self.enrolled + self.heard)

    @property
    def known_seconds(self) -> float:
        return self.seconds + float(np.linalg.norm(self.enrolled))


@dataclass(frozen=True)
class _Likeliest:
    voice: int | VoiceId
    likeness: float
    known_seconds: float


class _Refreshes(enum.Enum):
    ALWAYS = enum.auto()
    IF_ALIKE = enum.auto()
    NEVER = enum.auto()


@dataclass(frozen=True)
class _Name:
    text: str
    refreshes: _Refreshes
    kept_as: VoiceId | None


class Voices:
    def __init__(self, entries: VoiceEntries, *, tell: Callable[[VoicesChanged], None]) -> None:
        self._entries = entries
        self._tell = tell
        self._turns: dict[int, _Said] = {}
        self._said_by: dict[int, int] = {}
        self._enrolled: dict[int, _Vector] = {}
        self._not_here: dict[VoiceId, _Vector] = {}
        self._names: dict[int, _Name] = {}
        self._starts: dict[VoiceId, _Vector] = {}
        self._kept: dict[VoiceId, EnrolledVoice] = {}
        self._given: dict[VoiceId, EnrolledVoice] = {}
        self._told_names: Mapping[int, str] = {}
        self._told_said_by: Mapping[int, int] = {}
        self._ever_named: set[int] = set()

    def enroll(self, voices: Sequence[EnrolledVoice]) -> None:
        self._kept = {voice.id: voice for voice in voices}
        self._given = dict(self._kept)
        self._starts = {voice.id: _direction(np.array(voice.voiceprint)) for voice in voices}
        self._not_here = {voice.id: self._as_enrolled(voice) for voice in voices}

    def sounds_like(self, voiceprint: Sequence[float]) -> int | None:
        likeliest = self._likeliest(_direction(np.array(voiceprint)))
        if likeliest is None or likeliest.likeness < self._entries.one_person:
            return None
        voice = self._here(likeliest.voice)
        self._tell_changes()
        return voice

    def who_said(self, turn: int, voiceprint: Sequence[float], seconds: float) -> int:
        said = _Said(_direction(np.array(voiceprint)), max(seconds, _LEAST_SECONDS))
        was = self._said_by.pop(turn, None)
        likeliest = self._likeliest(said.direction)
        if likeliest is not None and likeliest.likeness >= self._needed(min(said.seconds, likeliest.known_seconds)):
            voice = self._here(likeliest.voice)
        elif was is not None and was not in self._said_by.values():
            voice = was
        else:
            voice = self._new(np.zeros_like(said.direction))
        self._turns[turn], self._said_by[turn] = said, voice
        while self._move_turns() or self._join_two():
            pass
        self._let_go_of_the_silent()
        self._tell_changes()
        return self._said_by[turn]

    def _new(self, enrolled: _Vector) -> int:
        voice = next(number for number in itertools.count(1) if number not in self._enrolled.keys() | self._ever_named)
        self._enrolled[voice] = enrolled
        return voice

    def _likeliest(self, direction: _Vector) -> _Likeliest | None:
        sounds = self._sounds() | {
            kept_as: _Sound(enrolled, np.zeros_like(enrolled), 0.0) for kept_as, enrolled in self._not_here.items()
        }
        alike = [
            _Likeliest(voice, float(sound.direction @ direction), sound.known_seconds)
            for voice, sound in sounds.items()
            if sound.known_seconds
        ]
        return max(alike, key=lambda each: each.likeness, default=None)

    def _here(self, voice: int | VoiceId) -> int:
        if isinstance(voice, int):
            return voice
        here = self._new(self._not_here.pop(voice))
        self._names[here] = _Name(self._kept[voice].name, _Refreshes.IF_ALIKE, voice)
        return here

    def _let_go_of_the_silent(self) -> None:
        for voice, sound in self._sounds().items():
            if not sound.known_seconds:
                del self._enrolled[voice]
                name = self._names.pop(voice, None)
                if name is not None and name.kept_as in self._kept:
                    self._not_here[name.kept_as] = self._as_enrolled(self._kept[name.kept_as])

    @staticmethod
    def _as_enrolled(voice: EnrolledVoice) -> _Vector:
        return _SEEDED_SECONDS * _direction(np.array(voice.voiceprint))

    def _needed(self, seconds: float) -> float:
        if seconds < self._entries.little_seconds:
            return 0.0
        return self._entries.like_nobody if seconds < self._entries.telling_seconds else self._entries.one_person

    def _sounds(self) -> dict[int, _Sound]:
        heard = {voice: np.zeros_like(enrolled) for voice, enrolled in self._enrolled.items()}
        seconds = dict.fromkeys(self._enrolled, 0.0)
        for turn, voice in self._said_by.items():
            said = self._turns[turn]
            heard[voice] += said.seconds * said.direction
            seconds[voice] += said.seconds
        return {voice: _Sound(enrolled, heard[voice], seconds[voice]) for voice, enrolled in self._enrolled.items()}

    def _move_turns(self) -> bool:
        sounds = self._sounds()
        voices, directions = list(sounds), np.array([sound.direction for sound in sounds.values()])
        moved = {}
        for turn, voice in self._said_by.items():
            said = self._turns[turn]
            if sounds[voice].known_seconds > said.seconds + 1e-6:
                likeness = directions @ said.direction
                best = int(likeness.argmax())
                if likeness[best] > likeness[voices.index(voice)] + 1e-6:
                    moved[turn] = voices[best]
        self._said_by |= moved
        return bool(moved)

    def _join_two(self) -> bool:
        sounds = self._sounds()
        alike = []
        for one, other in itertools.combinations(sounds, 2):
            needed = self._needed(min(sounds[one].known_seconds, sounds[other].known_seconds))
            likeness = float(sounds[one].direction @ sounds[other].direction)
            if likeness >= needed and not (one in self._names and other in self._names):
                alike.append((likeness, one, other))
        if alike:
            _, one, other = max(alike)
            self._join(one, other)
        return bool(alike)

    def name(self, voice: int, name: str, *, remember: bool) -> None:
        if name.strip() and voice in self._enrolled:
            self._name(voice, name, remember=remember)
            self._tell_changes()

    def _name(self, voice: int, name: str, *, remember: bool) -> None:
        if voice in self._names and self._was_mistaken(voice, name):
            self._give_back(voice)
        for other in [one for one, given in self._names.items() if _compared(given.text) == _compared(name)]:
            if other != voice:
                voice = self._join(voice, other)
        for known in [one for one in self._not_here if _compared(self._kept[one].name) == _compared(name)]:
            self._enrolled[voice] += self._not_here.pop(known)
            self._names.setdefault(voice, _Name(name, _Refreshes.NEVER, known))
        kept_as = self._names[voice].kept_as if voice in self._names else None
        if remember:
            self._names[voice] = _Name(name.strip(), _Refreshes.ALWAYS, self._kept_under(name.strip(), kept_as))
        else:
            self._names[voice] = _Name(name.strip(), _Refreshes.NEVER, kept_as)

    def _kept_under(self, name: str, kept_as: VoiceId | None) -> VoiceId:
        named = [voice.id for voice in self._kept.values() if _compared(voice.name) == _compared(name)]
        if kept_as in self._kept and (kept_as in named or not named):
            self._kept[kept_as] = replace(self._kept[kept_as], name=name)
            return kept_as
        into = named[0] if named else VoiceId(uuid.uuid4().hex)
        if kept_as in self._kept:
            del self._kept[kept_as]
            if kept_as in self._starts:
                self._starts.setdefault(into, self._starts.pop(kept_as))
        return into

    def _was_mistaken(self, voice: int, name: str) -> bool:
        sound, given = self._sounds()[voice], self._names[voice]
        is_another = given.kept_as is not None and _compared(name) != _compared(given.text)
        return (
            is_another
            and sound.seconds > 0
            and bool(sound.enrolled.any())
            and likeness(sound.enrolled, sound.heard) < self._entries.surely_them
        )

    def _give_back(self, voice: int) -> None:
        enrolled, kept_as = self._enrolled[voice], self._names.pop(voice).kept_as
        self._enrolled[voice] = np.zeros_like(enrolled)
        if kept_as in self._kept:
            self._not_here[kept_as] = enrolled

    def changed_elsewhere(self, voice_id: VoiceId, voice: EnrolledVoice | None) -> None:
        if voice is None:
            self._given.pop(voice_id, None)
        else:
            self._given[voice_id] = voice
        if voice_id in self._kept:
            if voice is None:
                self._forget(voice_id)
            else:
                self._change(voice)
        self._tell_changes()

    def _forget(self, kept_as: VoiceId) -> None:
        del self._kept[kept_as]
        self._starts.pop(kept_as, None)
        self._not_here.pop(kept_as, None)
        for number in self._holding(kept_as):
            self._names[number] = replace(self._names[number], refreshes=_Refreshes.NEVER, kept_as=None)

    def _change(self, voice: EnrolledVoice) -> None:
        was, self._kept[voice.id] = self._kept[voice.id], voice
        if voice.id in self._starts:
            self._starts[voice.id] = _direction(np.array(voice.voiceprint))
        if voice.id in self._not_here:
            self._not_here[voice.id] = self._as_enrolled(voice)
        for number in self._holding(voice.id):
            if _compared(self._names[number].text) == _compared(was.name):
                self._names[number] = replace(self._names[number], text=voice.name)

    def _holding(self, kept_as: VoiceId) -> list[int]:
        return [number for number, name in self._names.items() if name.kept_as == kept_as]

    def _tell_changes(self) -> None:
        self._refresh()
        names = {voice: name.text for voice, name in self._names.items()}
        told_names, self._told_names = self._told_names, names
        told_said_by, self._told_said_by = self._told_said_by, dict(self._said_by)
        self._ever_named |= names.keys()
        given, self._given = self._given, dict(self._kept)
        self._tell(
            VoicesChanged(
                {voice: name for voice, name in names.items() if told_names.get(voice) != name},
                {turn: self._said_by[turn] for turn, voice in told_said_by.items() if self._said_by[turn] != voice},
                tuple(voice for voice in self._given.values() if given.get(voice.id) != voice),
                tuple(voice_id for voice_id in given if voice_id not in self._given),
            )
        )

    def _refresh(self) -> None:
        sounds = self._sounds()
        for voice, name in self._names.items():
            if not sounds[voice].seconds or name.kept_as is None or name.refreshes is _Refreshes.NEVER:
                continue
            start, heard = self._starts.get(name.kept_as), _direction(sounds[voice].heard)
            if name.refreshes is _Refreshes.IF_ALIKE and (
                start is None or likeness(heard, start) < self._entries.surely_them
            ):
                continue
            refreshed = heard if start is None else (start + heard) / 2
            self._kept[name.kept_as] = EnrolledVoice(name.kept_as, name.text, tuple(refreshed.tolist()))

    def _join(self, one: int, other: int) -> int:
        sounds, shown = self._sounds(), frozenset(self._told_said_by.values())
        joins, into = sorted(
            (one, other),
            key=lambda voice: (voice in self._names, voice in shown, sounds[voice].seconds, -voice),
        )
        self._enrolled[into] += self._enrolled.pop(joins)
        self._said_by = {turn: into if voice == joins else voice for turn, voice in self._said_by.items()}
        if (name := self._names.pop(joins, None)) is not None:
            self._names.setdefault(into, name)
        return into


def likeness(one: Sequence[float] | _Vector, other: Sequence[float] | _Vector) -> float:
    return float(_direction(np.asarray(one)) @ _direction(np.asarray(other)))


def _direction(vector: _Vector) -> _Vector:
    direction: _Vector = vector / max(float(np.linalg.norm(vector)), 1e-9)
    return direction


def _compared(name: str) -> str:
    return name.strip().casefold()
