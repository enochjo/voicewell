import enum
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace

import numpy as np

from voicewell.session.transcript.local_speakers import LocalSpeaker
from voicewell.session.transcript.voice_decision import Pooled, Vector, VoiceDecisionNumbers, at_once
from voicewell.shared.desk_link import EnrolledVoice, VoiceId

_SEEDED_SECONDS = 10.0
_UPDATING_LINE = 0.63


class Voices:
    def __init__(self, enrolled: Sequence[EnrolledVoice], decision: VoiceDecisionNumbers) -> None:
        self._decision = decision
        self._names: dict[int, _Name] = {}
        self._enrolled = {_compared(voice.name): voice for voice in enrolled}
        self._kept = {_compared(voice.name): voice for voice in enrolled}
        self._given = {voice.id: voice for voice in enrolled}
        self._voices: dict[int, PooledVoice] = {}
        self._made = 0
        for voice in enrolled:
            seed = np.array(voice.voiceprint)
            seeded = self._new(Pooled(_SEEDED_SECONDS * seed / np.linalg.norm(seed), _SEEDED_SECONDS))
            self._names[seeded] = _Name(voice.name, _Refreshes.IF_ALIKE, _compared(voice.name))

    def _new(self, seed: Pooled | None) -> int:
        self._made += 1
        self._voices[self._made] = PooledVoice(seed)
        return self._made

    def join(self, local: LocalSpeaker) -> "Answer":
        voice, chance = self._likeliest(local)
        return self._put(local, voice, chance)

    def revisit(self, local: LocalSpeaker) -> "Answer | None":
        was = local.voice
        assert was is not None, "a Local speaker is revisited once in a voice"
        alone = self._voices[was].heard_without(local) is None
        voice, chance = self._likeliest(local)
        if voice == was or (voice is None and alone):
            return None
        self._voices[was].locals.remove(local)
        answer = self._put(local, voice, chance)
        if alone:
            self._merge(was, into=answer.voice)
        return answer

    def _likeliest(self, local: LocalSpeaker) -> tuple[int | None, float]:
        against = [
            (voice, heard)
            for voice, one in self._voices.items()
            if (heard := one.heard_without(local)) is not None
            and not any(at_once(local, other) for other in one.locals if other is not local)
        ]
        against.sort(key=lambda one: one[0] == local.voice)
        likeliest, chance = self._decision.likeliest(local.pooled, [heard for _, heard in against])
        return (None if likeliest is None else against[likeliest][0]), chance

    def _put(self, local: LocalSpeaker, voice: int | None, chance: float) -> "Answer":
        answer = Answer(self._new(None) if voice is None else voice, voice is None, chance)
        self._voices[answer.voice].locals.append(local)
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

    def name(self, voice: int, name: str, *, remember: bool) -> list[tuple[int, int]]:
        if not name.strip():
            return []
        merges: list[tuple[int, int]] = []
        same = [one for one, given in self._names.items() if one != voice and _compared(given.text) == _compared(name)]
        for other in same:
            merges.append(self._merged(voice, other=other))
            voice = merges[-1][1]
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
        del self._kept[was]
        given = self._enrolled.pop(was, None)
        holding = [number for number, name in self._names.items() if name.kept_as == was]
        if voice is None:
            for number in holding:
                if not self._voices[number].locals:
                    del self._voices[number], self._names[number]
                else:
                    self._names[number] = replace(self._names[number], refreshes=_Refreshes.NEVER, kept_as=None)
            return
        self._kept[_compared(voice.name)] = voice
        if given is not None:
            self._enrolled[_compared(voice.name)] = voice
        for number in holding:
            name = self._names[number]
            text = voice.name if _compared(name.text) == was else name.text
            self._names[number] = replace(name, text=text, kept_as=_compared(voice.name))

    def named(self) -> Mapping[int, str]:
        return {voice: name.text for voice, name in self._names.items()}

    def enrolled_changed(self) -> tuple[tuple[EnrolledVoice, ...], tuple[VoiceId, ...]]:
        self._refresh()
        given, self._given = self._given, {voice.id: voice for voice in self._kept.values()}
        return (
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
                given is None or _likeness(pooled, np.array(given.voiceprint)) < _UPDATING_LINE
            ):
                continue
            if given is not None:
                start = np.array(given.voiceprint)
                pooled = (start / np.linalg.norm(start) + pooled) / 2
            kept = self._kept.get(_compared(name.text))
            voice_id = VoiceId(uuid.uuid4().hex) if kept is None else kept.id
            self._kept[_compared(name.text)] = EnrolledVoice(voice_id, name.text, tuple(pooled.tolist()))

    def _merged(self, one: int, *, other: int) -> tuple[int, int]:
        mine, theirs = self._voices[one].all_seconds, self._voices[other].all_seconds
        merged, into = (one, other) if mine < theirs or (mine == theirs and one > other) else (other, one)
        self._merge(merged, into=into)
        return merged, into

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


@dataclass
class PooledVoice:
    seed: Pooled | None
    locals: list[LocalSpeaker] = field(default_factory=list)

    @property
    def all_seconds(self) -> float:
        return sum(local.pooled.seconds for local in self.locals) + (0.0 if self.seed is None else self.seed.seconds)

    def speech(self) -> Vector | None:
        return Pooled.together(local.pooled for local in self.locals).summed if self.locals else None

    def heard(self) -> Pooled | None:
        return self._with_the_seed(self.locals)

    def heard_without(self, one: LocalSpeaker) -> Pooled | None:
        return self._with_the_seed(local for local in self.locals if local is not one)

    def _with_the_seed(self, locals: Iterable[LocalSpeaker]) -> Pooled | None:
        parts = [local.pooled for local in locals]
        if self.seed is not None:
            parts.append(self.seed)
        return Pooled.together(parts) if parts else None

    def take(self, other: "PooledVoice") -> None:
        self.locals += other.locals
        if other.seed is not None:
            self.seed = other.seed if self.seed is None else Pooled.together([self.seed, other.seed])


@dataclass(frozen=True)
class Answer:
    voice: int
    made: bool
    chance: float


def _renamed(voice: EnrolledVoice, name: str) -> EnrolledVoice:
    return EnrolledVoice(voice.id, name.strip(), voice.voiceprint)


def _compared(name: str) -> str:
    return name.strip().casefold()


def _likeness(one: Vector, other: Vector) -> float:
    return float(one @ other / (np.linalg.norm(one) * np.linalg.norm(other)))
