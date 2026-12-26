import enum
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Self

import numpy as np

from voicewell.session.transcript.local_speakers import LocalSpeaker
from voicewell.session.transcript.voice_decision import Pooled, Vector, VoiceDecisionNumbers, at_once, likeness
from voicewell.shared.desk_link import EnrolledVoice, VoiceId

_SEEDED_SECONDS = 10.0
_UPDATING_LINE = 0.63


@dataclass(frozen=True)
class Merge:
    merged: int
    into: int


@dataclass(frozen=True)
class EnrolledChanged:
    keep: tuple[EnrolledVoice, ...]
    forget: tuple[VoiceId, ...]


class Voices:
    def __init__(self, enrolled: Sequence[EnrolledVoice], decision: VoiceDecisionNumbers) -> None:
        self._decision = decision
        self._names: dict[int, _Name] = {}
        self._enrolled = {_compared(voice.name): voice for voice in enrolled}
        self._kept = {_compared(voice.name): voice for voice in enrolled}
        self._given = {voice.id: voice for voice in enrolled}
        self._voices: dict[int, _PooledVoice] = {}
        self._made = 0
        for voice in enrolled:
            seed = np.array(voice.voiceprint)
            seeded = self._new(Pooled(_SEEDED_SECONDS * seed / np.linalg.norm(seed), _SEEDED_SECONDS))
            self._names[seeded] = _Name(voice.name, _Refreshes.IF_ALIKE, _compared(voice.name))

    def _new(self, seed: Pooled | None) -> int:
        self._made += 1
        self._voices[self._made] = _PooledVoice(seed)
        return self._made

    def join(self, local: LocalSpeaker) -> "Answer":
        return self._put(local, self._likeliest(local))

    def revisit(self, local: LocalSpeaker) -> "Answer | None":
        was = local.voice
        assert was is not None, "a Local speaker is revisited once in a voice"
        alone = self._voices[was].heard_without(local) is None
        likeliest = self._likeliest(local)
        if likeliest.voice == was or (likeliest.voice is None and alone):
            return None
        self._voices[was].remove(local)
        answer = self._put(local, likeliest)
        if alone:
            self._merge(was, into=answer.voice)
        return answer

    def _likeliest(self, local: LocalSpeaker) -> "_Likeliest":
        against = [
            (voice, heard)
            for voice, one in self._voices.items()
            if (heard := one.heard_without(local)) is not None
            and not any(at_once(local, other) for other in one.locals if other is not local)
        ]
        against.sort(key=lambda one: one[0] == local.voice)
        chances = self._decision.chances(local.pooled, dict(against))
        likeliest = max(chances, key=chances.__getitem__)
        return _Likeliest(likeliest, chances[likeliest])

    def _put(self, local: LocalSpeaker, likeliest: "_Likeliest") -> "Answer":
        made = likeliest.voice is None
        answer = Answer(self._new(None) if likeliest.voice is None else likeliest.voice, made, likeliest.chance)
        self._voices[answer.voice].add(local)
        local.voice = answer.voice
        return answer

    def heard_at_once_in_its_voice(self, local: LocalSpeaker) -> list[LocalSpeaker]:
        assert local.voice is not None
        return [other for other in self.locals_of(local.voice) if other is not local and at_once(local, other)]

    def locals_of(self, voice: int) -> tuple[LocalSpeaker, ...]:
        return tuple(self._voices[voice].locals)

    def heard(self) -> list[tuple[int, Pooled]]:
        return [(voice, heard) for voice, one in self._voices.items() if (heard := one.heard()) is not None]

    def __contains__(self, voice: int) -> bool:
        return voice in self._voices

    def name(self, voice: int, name: str, *, remember: bool) -> list[Merge]:
        if not name.strip():
            return []
        merges: list[Merge] = []
        same = [one for one, given in self._names.items() if one != voice and _compared(given.text) == _compared(name)]
        for other in same:
            merges.append(self._merged(voice, other=other))
            voice = merges[-1].into
        kept_as = self._names[voice].kept_as if voice in self._names else None
        if not remember:
            self._names[voice] = _Name(name.strip(), _Refreshes.NEVER, kept_as)
            return merges
        if kept_as is not None and kept_as != _compared(name) and (renamed := self._kept.pop(kept_as, None)):
            self._kept.setdefault(_compared(name), _renamed(renamed, name))
            if (given := self._enrolled.pop(kept_as, None)) is not None:
                self._enrolled.setdefault(_compared(name), _renamed(given, name))
        self._names[voice] = _Name(name.strip(), _Refreshes.ALWAYS, _compared(name))
        return merges

    def changed_elsewhere(self, voice_id: VoiceId, voice: EnrolledVoice | None) -> None:
        if voice is None:
            self._given.pop(voice_id, None)
        else:
            self._given[voice_id] = voice
        was = next((name for name, kept in self._kept.items() if kept.id == voice_id), None)
        if was is None:
            return
        if voice is None:
            self._forget(was)
        else:
            self._change(was, voice)

    def _forget(self, kept_as: str) -> None:
        del self._kept[kept_as]
        self._enrolled.pop(kept_as, None)
        for number in self._holding(kept_as):
            if self._voices[number].locals:
                self._names[number] = replace(self._names[number], refreshes=_Refreshes.NEVER, kept_as=None)
            else:
                del self._voices[number], self._names[number]

    def _change(self, kept_as: str, voice: EnrolledVoice) -> None:
        del self._kept[kept_as]
        self._kept[_compared(voice.name)] = voice
        if self._enrolled.pop(kept_as, None) is not None:
            self._enrolled[_compared(voice.name)] = voice
        for number in self._holding(kept_as):
            name = self._names[number]
            text = voice.name if _compared(name.text) == kept_as else name.text
            self._names[number] = replace(name, text=text, kept_as=_compared(voice.name))

    def _holding(self, kept_as: str) -> list[int]:
        return [number for number, name in self._names.items() if name.kept_as == kept_as]

    def named(self) -> Mapping[int, str]:
        return {voice: name.text for voice, name in self._names.items()}

    def enrolled_changed(self) -> EnrolledChanged:
        self._refresh()
        given, self._given = self._given, {voice.id: voice for voice in self._kept.values()}
        return EnrolledChanged(
            tuple(voice for voice in self._given.values() if given.get(voice.id) != voice),
            tuple(voice_id for voice_id in given if voice_id not in self._given),
        )

    def _refresh(self) -> None:
        for voice, name in self._names.items():
            summed = self._voices[voice].speech()
            if summed is None or name.refreshes is _Refreshes.NEVER:
                continue
            pooled = summed / np.linalg.norm(summed)
            given = self._enrolled.get(_compared(name.text))
            if name.refreshes is _Refreshes.IF_ALIKE and (
                given is None or likeness(pooled, np.array(given.voiceprint)) < _UPDATING_LINE
            ):
                continue
            if given is not None:
                start = np.array(given.voiceprint)
                pooled = (start / np.linalg.norm(start) + pooled) / 2
            kept = self._kept.get(_compared(name.text))
            voice_id = VoiceId(uuid.uuid4().hex) if kept is None else kept.id
            self._kept[_compared(name.text)] = EnrolledVoice(voice_id, name.text, tuple(pooled.tolist()))

    def _merged(self, one: int, *, other: int) -> Merge:
        mine, theirs = self._voices[one].all_seconds, self._voices[other].all_seconds
        merged, into = (one, other) if mine < theirs or (mine == theirs and one > other) else (other, one)
        self._merge(merged, into=into)
        return Merge(merged, into)

    def _merge(self, merged: int, *, into: int) -> None:
        for local in self._voices[merged].locals:
            local.voice = into
        self._voices[into].take(self._voices.pop(merged))
        if (name := self._names.pop(merged, None)) is not None and into not in self._names:
            self._names[into] = name


class _Refreshes(enum.Enum):
    ALWAYS = enum.auto()
    IF_ALIKE = enum.auto()
    NEVER = enum.auto()


@dataclass(frozen=True)
class _Name:
    text: str
    refreshes: _Refreshes
    kept_as: str | None


class _PooledVoice:
    def __init__(self, seed: Pooled | None) -> None:
        self._seed = seed
        self._locals: list[LocalSpeaker] = []

    @property
    def locals(self) -> Sequence[LocalSpeaker]:
        return self._locals

    @property
    def all_seconds(self) -> float:
        return sum(local.pooled.seconds for local in self._locals) + (0.0 if self._seed is None else self._seed.seconds)

    def speech(self) -> Vector | None:
        return Pooled.together(local.pooled for local in self._locals).summed if self._locals else None

    def heard(self) -> Pooled | None:
        return self._with_the_seed(self._locals)

    def heard_without(self, one: LocalSpeaker) -> Pooled | None:
        return self._with_the_seed(local for local in self._locals if local is not one)

    def _with_the_seed(self, heard: Iterable[LocalSpeaker]) -> Pooled | None:
        parts = [local.pooled for local in heard]
        if self._seed is not None:
            parts.append(self._seed)
        return Pooled.together(parts) if parts else None

    def add(self, local: LocalSpeaker) -> None:
        self._locals.append(local)

    def remove(self, local: LocalSpeaker) -> None:
        self._locals.remove(local)

    def take(self, other: Self) -> None:
        self._locals += other._locals
        if other._seed is not None:
            self._seed = other._seed if self._seed is None else Pooled.together([self._seed, other._seed])


@dataclass(frozen=True)
class _Likeliest:
    voice: int | None
    chance: float


@dataclass(frozen=True)
class Answer:
    voice: int
    made: bool
    chance: float


def _renamed(voice: EnrolledVoice, name: str) -> EnrolledVoice:
    return EnrolledVoice(voice.id, name.strip(), voice.voiceprint)


def _compared(name: str) -> str:
    return name.strip().casefold()
