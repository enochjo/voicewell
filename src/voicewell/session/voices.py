import enum
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Self

import numpy as np
import numpy.typing as npt

from voicewell.session.config import VoiceEntries
from voicewell.shared.desk_link import EnrolledVoice, VoiceId

__all__ = ["Merged", "Voices", "VoicesChanged", "likeness"]

_SEEDED_SECONDS = 10.0

type _Vector = npt.NDArray[np.float64]


@dataclass(frozen=True)
class Merged:
    voice: int
    into: int


@dataclass(frozen=True)
class VoicesChanged:
    names: Mapping[int, str]
    merged: tuple[Merged, ...]
    keep: tuple[EnrolledVoice, ...]
    forget: tuple[VoiceId, ...]


@dataclass(frozen=True)
class _Sound:
    enrolled: _Vector
    heard: _Vector
    seconds: float

    @property
    def direction(self) -> _Vector:
        return _direction(self.enrolled + self.heard)

    def and_also(self, other: Self) -> Self:
        return replace(
            self,
            enrolled=self.enrolled + other.enrolled,
            heard=self.heard + other.heard,
            seconds=self.seconds + other.seconds,
        )


@dataclass(frozen=True)
class _Likeliest:
    voice: int | None
    likeness: float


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
        self._sounds: dict[int, _Sound] = {}
        self._names: dict[int, _Name] = {}
        self._starts: dict[VoiceId, _Vector] = {}
        self._kept: dict[VoiceId, EnrolledVoice] = {}
        self._given: dict[VoiceId, EnrolledVoice] = {}
        self._told: Mapping[int, str] = {}
        self._merged: list[Merged] = []
        self._made = 0

    def enroll(self, voices: Sequence[EnrolledVoice]) -> None:
        self._kept = {voice.id: voice for voice in voices}
        self._given = dict(self._kept)
        for voice in voices:
            start = self._starts[voice.id] = _direction(np.array(voice.voiceprint))
            sound = _Sound(_SEEDED_SECONDS * start, np.zeros_like(start), 0.0)
            self._names[self._new(sound)] = _Name(voice.name, _Refreshes.IF_ALIKE, voice.id)
        self._tell_changes()

    def _new(self, sound: _Sound) -> int:
        self._made += 1
        self._sounds[self._made] = sound
        return self._made

    def sounds_like(self, voiceprint: Sequence[float]) -> int | None:
        likeliest = self._likeliest(_direction(np.array(voiceprint)))
        return likeliest.voice if likeliest.likeness >= self._entries.same_voice else None

    def who_said(self, voiceprint: Sequence[float], seconds: float) -> int:
        voice = self._add(voiceprint, seconds)
        self._tell_changes()
        return voice

    def _add(self, voiceprint: Sequence[float], seconds: float) -> int:
        way = _direction(np.array(voiceprint))
        said = _Sound(np.zeros_like(way), way * seconds, seconds)
        likeliest = self._likeliest(way)
        voice = likeliest.voice
        tells = seconds >= self._entries.telling_seconds
        hardly_heard = voice is not None and 0 < self._sounds[voice].seconds < self._entries.telling_seconds
        needed = self._entries.same_voice if tells and not hardly_heard else self._entries.like_nobody
        if voice is None or likeliest.likeness < needed:
            return self._new(said)
        if tells:
            self._sounds[voice] = self._sounds[voice].and_also(said)
            voice = self._join_any_now_alike(voice)
        return voice

    def _likeliest(self, voiceprint: _Vector) -> _Likeliest:
        likeness = {voice: float(sound.direction @ voiceprint) for voice, sound in self._sounds.items()}
        voice = max(likeness, key=likeness.__getitem__, default=None)
        return _Likeliest(voice, -1.0 if voice is None else likeness[voice])

    def _join_any_now_alike(self, voice: int) -> int:
        own = self._sounds[voice].direction
        for other, sound in list(self._sounds.items()):
            both_named = voice in self._names and other in self._names
            if other != voice and not both_named and float(own @ sound.direction) >= self._entries.one_person:
                return self._join(voice, other)
        return voice

    def name(self, voice: int, name: str, *, remember: bool) -> None:
        if name.strip() and voice in self._sounds:
            self._name(voice, name, remember=remember)
            self._tell_changes()

    def _name(self, voice: int, name: str, *, remember: bool) -> None:
        if voice in self._names and self._was_mistaken(voice, name):
            self._give_back(voice)
        for other in [one for one, given in self._names.items() if _compared(given.text) == _compared(name)]:
            if other != voice:
                voice = self._join(voice, other)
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
        sound, given = self._sounds[voice], self._names[voice]
        is_another = given.kept_as is not None and _compared(name) != _compared(given.text)
        return (
            is_another
            and sound.seconds > 0
            and bool(sound.enrolled.any())
            and likeness(sound.enrolled, sound.heard) < self._entries.one_person
        )

    def _give_back(self, voice: int) -> None:
        sound, nothing = self._sounds[voice], np.zeros_like(self._sounds[voice].heard)
        self._names[self._new(_Sound(sound.enrolled, nothing, 0.0))] = self._names.pop(voice)
        self._sounds[voice] = replace(sound, enrolled=nothing)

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
        for number in self._holding(kept_as):
            if self._sounds[number].seconds:
                self._names[number] = replace(self._names[number], refreshes=_Refreshes.NEVER, kept_as=None)
            else:
                del self._sounds[number], self._names[number]

    def _change(self, voice: EnrolledVoice) -> None:
        was, self._kept[voice.id] = self._kept[voice.id], voice
        if voice.id in self._starts:
            self._starts[voice.id] = _direction(np.array(voice.voiceprint))
        for number in self._holding(voice.id):
            if _compared(self._names[number].text) == _compared(was.name):
                self._names[number] = replace(self._names[number], text=voice.name)

    def _holding(self, kept_as: VoiceId) -> list[int]:
        return [number for number, name in self._names.items() if name.kept_as == kept_as]

    def _tell_changes(self) -> None:
        self._refresh()
        names = {voice: name.text for voice, name in self._names.items()}
        told, self._told = self._told, names
        merged, self._merged = self._merged, []
        given, self._given = self._given, dict(self._kept)
        self._tell(
            VoicesChanged(
                {voice: name for voice, name in names.items() if told.get(voice) != name},
                tuple(merged),
                tuple(voice for voice in self._given.values() if given.get(voice.id) != voice),
                tuple(voice_id for voice_id in given if voice_id not in self._given),
            )
        )

    def _refresh(self) -> None:
        for voice, name in self._names.items():
            sound = self._sounds[voice]
            if not sound.seconds or name.kept_as is None or name.refreshes is _Refreshes.NEVER:
                continue
            start, heard = self._starts.get(name.kept_as), _direction(sound.heard)
            if name.refreshes is _Refreshes.IF_ALIKE and (
                start is None or likeness(heard, start) < self._entries.one_person
            ):
                continue
            refreshed = heard if start is None else (start + heard) / 2
            self._kept[name.kept_as] = EnrolledVoice(name.kept_as, name.text, tuple(refreshed.tolist()))

    def _join(self, one: int, other: int) -> int:
        joins, into = sorted(
            (one, other), key=lambda voice: (voice in self._names, self._sounds[voice].seconds, -voice)
        )
        self._sounds[into] = self._sounds[into].and_also(self._sounds.pop(joins))
        if (name := self._names.pop(joins, None)) is not None:
            self._names.setdefault(into, name)
        self._merged.append(Merged(joins, into))
        return into


def likeness(one: Sequence[float] | _Vector, other: Sequence[float] | _Vector) -> float:
    return float(_direction(np.asarray(one)) @ _direction(np.asarray(other)))


def _direction(vector: _Vector) -> _Vector:
    direction: _Vector = vector / max(float(np.linalg.norm(vector)), 1e-9)
    return direction


def _compared(name: str) -> str:
    return name.strip().casefold()
