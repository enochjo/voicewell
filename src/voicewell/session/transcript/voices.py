"""Voices: each voice's speech pooled, and every rule about Voice names and the Group's Enrolled voices, which are
voices from the session's start, in one place."""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType

import numpy as np
import numpy.typing as npt

from voicewell.session.group_voices import EnrolledVoice
from voicewell.session.hearing import Voiceprint
from voicewell.session.transcript.local_speakers import LocalSpeaker
from voicewell.session.transcript.voice_decision import Pooled, VoiceDecisionNumbers, at_once

# How much a Enrolled voice's start-of-session copy weighs in its voice, as seconds of speech, a whole voice's, so live
# speech soon outweighs it. An unmeasured starting value (ADR 186).
SEEDED_SECONDS = 10.0
# The Updating line, a likeness, so one wrong match doesn't change who a Enrolled voice sounds like: where about
# 1 in 1,000 pairs of strangers' pooled voices pass (docs/research/updating-line.md).
UPDATING_LINE = 0.63

type _Vector = npt.NDArray[np.float64]


class Voices:
    """The Voices made so far, numbered from 1 in the order made, the first one per `enrolled` voice, named.
    One Voice name is one person: names differing only in capitals and end spaces are one, and a name given to two
    voices merges them. A voice renamed takes its Enrolled voice with it, the
    same voice under the new name, unless the new name has one already."""

    def __init__(self, enrolled: Sequence[EnrolledVoice], decision: VoiceDecisionNumbers) -> None:
        self._decision = decision
        # Each named voice's Voice name, as last given, in the order first named.
        self._names: dict[int, str] = {}
        # The named voices whose name came with them from the Group's Enrolled voices, not given by a person.
        self._seeded: set[int] = set()
        # The Group's Enrolled voices as given at the start of the session, the ones each refresh is half of, by
        # their names as compared.
        self._enrolled = {_compared(voice.name): voice for voice in enrolled}
        # The Group's Enrolled voices as they are to be kept, by their names as compared.
        self._kept = {_compared(voice.name): voice for voice in enrolled}
        # The Group's Enrolled voices as last given, or as changed elsewhere since, by their ids.
        self._given = {voice.id: voice for voice in enrolled}
        # The named voices whose Enrolled voice was forgotten elsewhere, kept again only once a person names them.
        self._unkept: set[int] = set()
        # Each voice made and not merged into another, with its Local speakers.
        self._voices: dict[int, PooledVoice] = {}
        self._made = 0
        for voice in enrolled:
            # As if heard just as the session started, a whole voice's worth, though no Local speaker is in it yet.
            seed = np.array(voice.voiceprint.values)
            seeded = self._new()
            self._voices[seeded] = PooledVoice(
                seed=SEEDED_SECONDS * seed / np.linalg.norm(seed), seed_seconds=SEEDED_SECONDS
            )
            self._names[seeded] = voice.name
            self._seeded.add(seeded)

    def _new(self) -> int:
        """A new voice, with no Local speaker yet."""
        self._made += 1
        self._voices[self._made] = PooledVoice()
        return self._made

    def join(self, local: LocalSpeaker) -> "Answer":
        """Joins `local`, in no voice yet, to the Voice decision's likeliest answer: a voice never heard at once with it
        on its Phone, or a new one."""
        voice, chance = self._likeliest(local)
        return self._put(local, voice, chance)

    def revisit(self, local: LocalSpeaker) -> "Answer | None":
        """Asks the Voice decision again of `local`, against its voice without it, and moves it if its likeliest answer
        is now another voice, giving that. A voice left with nothing merges into the one it moved to."""
        was = local.voice
        assert was is not None, "a Local speaker is revisited once in a voice"
        alone = self._voices[was].pooled(but=local) is None
        voice, chance = self._likeliest(local)
        # Someone new is itself, when it is alone in its voice.
        if voice == was or (voice is None and alone):
            return None
        self._voices[was].locals.remove(local)
        answer = self._put(local, voice, chance)
        if alone:
            self._merge(was, answer.voice)
        return answer

    def _likeliest(self, local: LocalSpeaker) -> tuple[int | None, float]:
        """The Voice decision's likeliest answer for `local`, None for someone new, and its chance: among the voices,
        each heard without it, with nobody else in them heard at once with it on its Phone."""
        against = [
            (voice, heard)
            for voice, one in self._voices.items()
            if (heard := one.pooled(but=local)) is not None
            and not any(at_once(local, other) for other in one.locals if other is not local)
        ]
        # Its own voice comes last, so another as likely wins.
        against.sort(key=lambda one: one[0] == local.voice)
        likeliest, chance = self._decision.likeliest(local.pooled, [heard for _, heard in against])
        return (None if likeliest is None else against[likeliest][0]), chance

    def _put(self, local: LocalSpeaker, voice: int | None, chance: float) -> "Answer":
        """Puts `local` in `voice`, a new one if None, the answer of chance `chance`."""
        answer = Answer(self._new() if voice is None else voice, voice is None, chance)
        self._voices[answer.voice].locals.append(local)
        local.voice = answer.voice
        return answer

    def heard_at_once_in_its_voice(self, local: LocalSpeaker) -> list[LocalSpeaker]:
        """The other Local speakers of `local`'s voice heard at once with it on its Phone."""
        assert local.voice is not None
        return [other for other in self.locals_of(local.voice) if other is not local and at_once(local, other)]

    def locals_of(self, voice: int) -> tuple[LocalSpeaker, ...]:
        """The Local speakers in `voice`, one not merged."""
        return tuple(self._voices[voice].locals)

    def heard(self) -> list[tuple[int, Pooled]]:
        """Each voice made and not merged into another, with its speech as the Voice decision hears it."""
        return [(voice, heard) for voice, one in self._voices.items() if (heard := one.pooled()) is not None]

    def __contains__(self, voice: int) -> bool:
        """Whether `voice` is one made so far and not merged into another."""
        return voice in self._voices

    def name(self, voice: int, name: str) -> list[tuple[int, int]]:
        """Gives `voice`, one not merged, the Voice name `name`, merging any other voice of that name with it and giving
        each merge. A name of nothing but spaces names nobody."""
        if not name.strip():
            return []
        merges: list[tuple[int, int]] = []
        same = [one for one, given in self._names.items() if one != voice and _compared(given) == _compared(name)]
        for other in same:
            merges.append(self._merged(voice, other))
            voice = merges[-1][1]
        was = _compared(self._names.get(voice, name))
        if was != _compared(name) and (renamed := self._kept.pop(was, None)):
            # A name put right: the same Enrolled voice, unless the new name has one.
            self._kept.setdefault(_compared(name), _renamed(renamed, name))
            if (given := self._enrolled.pop(was, None)) is not None:
                self._enrolled.setdefault(_compared(name), _renamed(given, name))
        self._names[voice] = name.strip()
        self._seeded.discard(voice)
        self._unkept.discard(voice)
        return merges

    def changed_elsewhere(self, voice_id: str, voice: EnrolledVoice | None) -> None:
        """Follows a change made elsewhere to the Enrolled voice whose id is `voice_id`: forgotten if `voice` is None,
        so no longer kept, and its voice gone if it hasn't spoken, or else now `voice`, its voices taking its name."""
        if voice is None:
            self._given.pop(voice_id, None)
        else:
            self._given[voice_id] = voice
        was = next((name for name, kept in self._kept.items() if kept.id == voice_id), None)
        if was is None:
            # This session no longer keeps it, so has nothing to follow.
            return
        del self._kept[was]
        given = self._enrolled.pop(was, None)
        holding = [number for number, name in self._names.items() if _compared(name) == was]
        if voice is None:
            for number in holding:
                if not self._voices[number].locals:
                    del self._voices[number], self._names[number]
                    self._seeded.discard(number)
                else:
                    self._unkept.add(number)
            return
        self._kept[_compared(voice.name)] = voice
        if given is not None:
            self._enrolled[_compared(voice.name)] = voice
        for number in holding:
            self._names[number] = voice.name

    def named(self) -> Mapping[int, str]:
        """Each named voice's Voice name, by the voice, as it stands now; it follows later names."""
        return MappingProxyType(self._names)

    def enrolled_changed(self) -> tuple[tuple[EnrolledVoice, ...], tuple[str, ...]]:
        """The Group's Enrolled voices to keep that are new or changed since last given, and the id of each to forget.
        A change made elsewhere is followed, so never given back."""
        self._refresh()
        given, self._given = self._given, {voice.id: voice for voice in self._kept.values()}
        return (
            tuple(voice for voice in self._given.values() if given.get(voice.id) != voice),
            tuple(voice_id for voice_id in given if voice_id not in self._given),
        )

    def _refresh(self) -> None:
        """Brings the Enrolled voices to keep up to date: those given at the start each refreshed by the speech its
        voice heard, if any, and each new name a person gave."""
        for voice, name in self._names.items():
            summed = self._voices[voice].speech()
            if summed is None or voice in self._unkept:
                continue
            pooled = summed / np.linalg.norm(summed)
            given = self._enrolled.get(_compared(name))
            if voice in self._seeded:
                # Only a Enrolled voice given at the start is ever seeded; joined by sound alone, its speech refreshes
                # it only if it sounds like it.
                assert given is not None
                if _likeness(pooled, np.array(given.voiceprint.values)) < UPDATING_LINE:
                    continue
            if given is not None:
                # Half from the start-of-session copy at every keep, so refreshes don't compound in a session.
                start = np.array(given.voiceprint.values)
                pooled = (start / np.linalg.norm(start) + pooled) / 2
            kept = self._kept.get(_compared(name))
            # A Enrolled voice keeps its id for good; a new one gets one never given before.
            voice_id = uuid.uuid4().hex if kept is None else kept.id
            self._kept[_compared(name)] = EnrolledVoice(voice_id, name, Voiceprint(tuple(pooled.tolist())))

    def _merged(self, one: int, other: int) -> tuple[int, int]:
        """Merges the one of `one` and `other` holding less speech, or else the later made, into the other, and gives
        the voice merged and the one it was merged into. Its name goes with it, unless the other has one."""
        mine, theirs = self._voices[one].all_seconds, self._voices[other].all_seconds
        merged, into = (one, other) if mine < theirs or (mine == theirs and one > other) else (other, one)
        self._merge(merged, into)
        return merged, into

    def _merge(self, merged: int, into: int) -> None:
        """Merges `merged` into `into`. Its name goes with it, unless `into` has one."""
        for local in self._voices[merged].locals:
            local.voice = into
        self._voices[into].take(self._voices.pop(merged))
        if (name := self._names.pop(merged, None)) is not None and into not in self._names:
            self._names[into] = name
            if merged in self._seeded:
                self._seeded.add(into)
            if merged in self._unkept:
                self._unkept.add(into)
        self._seeded.discard(merged)
        self._unkept.discard(merged)


@dataclass
class PooledVoice:
    """One voice's Local speakers, whose speech is pooled as each Local speaker pools its own. A voice of a Enrolled voice
    also holds its start-of-session copy, `seed`, weighed as `seed_seconds` of speech."""

    locals: list[LocalSpeaker] = field(default_factory=list)
    seed: _Vector | None = None
    seed_seconds: float = 0.0

    @property
    def all_seconds(self) -> float:
        return sum(local.pooled.seconds for local in self.locals) + self.seed_seconds

    def speech(self) -> _Vector | None:
        """Its Local speakers' speech pooled, without its start-of-session copy; None before any."""
        return Pooled.together(local.pooled for local in self.locals).summed if self.locals else None

    def pooled(self, but: LocalSpeaker | None = None) -> Pooled | None:
        """The voice as the Voice decision hears it, its start-of-session copy with its speech, leaving out `but`'s; None
        with nothing else."""
        parts = [local.pooled for local in self.locals if local is not but]
        if self.seed is not None:
            parts.append(Pooled(self.seed, self.seed_seconds))
        return Pooled.together(parts) if parts else None

    def take(self, other: "PooledVoice") -> None:
        """Takes `other`'s Local speakers, and its start-of-session copy, into this voice."""
        self.locals += other.locals
        if other.seed is not None:
            self.seed = other.seed.copy() if self.seed is None else self.seed + other.seed
        self.seed_seconds += other.seed_seconds


@dataclass(frozen=True)
class Answer:
    """The Voice decision's likeliest answer for a Local speaker: its voice, whether made for it, and its chance."""

    voice: int
    made: bool
    chance: float


def _renamed(voice: EnrolledVoice, name: str) -> EnrolledVoice:
    """The Enrolled voice `voice`, the same voice by its id, under the Voice name `name`."""
    return EnrolledVoice(voice.id, name.strip(), voice.voiceprint)


def _compared(name: str) -> str:
    """`name` as Voice names are compared: one name, whatever its capitals and its spaces at the ends."""
    return name.strip().casefold()


def _likeness(one: _Vector, other: _Vector) -> float:
    """How alike two voiceprints' values point, from -1 to 1: 1 for pointing the same way."""
    return float(one @ other / (np.linalg.norm(one) * np.linalg.norm(other)))
