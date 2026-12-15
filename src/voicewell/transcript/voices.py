"""Temporary voices: each voice's speech pooled, when two whole voices are joined, and every rule about Voice names and
the Group's Remembered voices, in one place."""

import collections
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

from voicewell.hearing import Voiceprint
from voicewell.transcript.speaker_scorer import (
    RECENT_SECONDS,
    WHOLE_VOICE_SECONDS,
    SpeakerScorerNumbers,
    TurnHeard,
    VoiceHeard,
    VoiceVsVoiceNumbers,
    group,
    rooms_of,
    voice_vs_voice,
)

# The Recognising line, a likeness: the owner's pick from full Bench runs, 54.8% Named right and 14.4% Named wrong
# (docs/research/recognising-line.md).
RECOGNISING_LINE = 0.50
# The Updating line, a likeness, so one wrong match doesn't change who a Remembered voice sounds like: where about
# 1 in 1,000 pairs of strangers' pooled voices pass (docs/research/updating-line.md).
UPDATING_LINE = 0.63

type _Vector = npt.NDArray[np.float64]


@dataclass(frozen=True)
class RememberedVoice:
    """One person the session's Group remembers, by the voice's own permanent `id`: their Voice name, and the
    Voiceprint pooled from their speech."""

    id: str
    name: str
    voiceprint: Voiceprint


class TemporaryVoices:
    """The Temporary voices made so far, numbered from 1 in the order made. One Voice name is one person: names that
    differ only in capitals and end spaces are one, and a name given to two voices joins them, however unalike. A voice
    with no name may be recognised by sound as one of `remembered`. A voice renamed takes its Remembered voice with it,
    the same voice under the new name, unless the new name has one already."""

    def __init__(self, remembered: Sequence[RememberedVoice]) -> None:
        # Each named voice's Voice name, as last given, in the order first named.
        self._names: dict[int, str] = {}
        # The named voices whose name was recognised by sound, not given by a person.
        self._recognised: set[int] = set()
        # The Group's Remembered voices as given at the start of the session, the only ones a voice is recognised as
        # and the ones each refresh is half of, by their names as compared.
        self._remembered = {_compared(voice.name): voice for voice in remembered}
        # The voices whose pooled Voiceprint changed since they were last compared with the Remembered voices.
        self._changed: set[int] = set()
        # The Group's Remembered voices as they are to be kept, by their names as compared.
        self._kept = {_compared(voice.name): voice for voice in remembered}
        # The named voices whose Remembered voice was forgotten elsewhere, kept again only once a person names them.
        self._unkept: set[int] = set()
        # Each voice made and not joined into another, with its finished turns pooled.
        self._voices: dict[int, _Voice] = {}
        self._made = 0
        # Each Phone's finished turns' Voiceprints, each scaled to a length of 1, summed, with how many.
        self._rooms: dict[str, _Sum] = {}

    def new(self) -> int:
        """A new voice, with no turn pooled yet."""
        self._made += 1
        self._voices[self._made] = _Voice()
        return self._made

    def pool(self, voice: int, phone: str, voiceprint: _Vector, start: float, end: float) -> None:
        """Pools a finished turn of `voice`'s, heard on the Phone named `phone` from `start` to `end` on the session's
        clock, its Voiceprint scaled to a length of 1, `voiceprint`, into the voice and the Phone's room."""
        self._voices[voice].add(phone, voiceprint, start, end)
        self._rooms[phone] = self._rooms.get(phone, _Sum.none()).plus(voiceprint, 1)
        self._changed.add(voice)

    def group(
        self, turns: Sequence[TurnHeard], had: Sequence[int | None], numbers: SpeakerScorerNumbers, dial: float
    ) -> tuple[list[tuple[int, float | None, float | None]], set[int]]:
        """Groups a beat's `turns`, each with the voice it `had` so far, into voices at the join dial `dial`. Gives each
        turn's voice and likeliest chances, and the voices made here; a turn going on keeps its voice beat to beat."""
        voices = self._heard(min((turn.start for turn in turns), default=0.0))
        grouped = group(turns, voices, self._rooms_so_far(), numbers, dial)
        new: dict[int, int] = {}
        made: set[int] = set()
        taken = {voice for voice, _, _, _ in grouped if voice is not None}
        for together in dict.fromkeys(place for voice, place, _, _ in grouped if voice is None):
            members = [at for at, (_, place, _, _) in enumerate(grouped) if place == together]
            was = had[max(members, key=lambda at: turns[at].seconds)]
            if was is not None and was in self._voices and was not in voices and was not in taken:
                new[together] = was
            else:
                new[together] = self.new()
                made.add(new[together])
            taken.add(new[together])
        return [
            (voice if voice is not None else new[place], against_voice, against_turn)
            for voice, place, against_voice, against_turn in grouped
        ], made

    def _heard(self, since: float) -> dict[int, tuple[VoiceHeard, list[tuple[str, float, float]]]]:
        """Each voice with a turn pooled, as the speaker scorer hears it, with each of its turns ending after `since`
        on the session's clock, as its Phone's name, start and end."""
        return {
            voice: (one.heard(), [stretch for stretch in one.stretches if stretch[2] > since])
            for voice, one in self._voices.items()
            if one.summed is not None
        }

    def _rooms_so_far(self) -> dict[str, _Vector]:
        """Each Phone's room so far, by its name."""
        return rooms_of({phone: (room.values, room.count) for phone, room in self._rooms.items()})

    def __contains__(self, voice: int) -> bool:
        """Whether `voice` is one made so far and not joined into another."""
        return voice in self._voices

    def join(self, now: float, numbers: VoiceVsVoiceNumbers, dial: float) -> list[tuple[int, int, float | None]]:
        """Joins, likeliest first, every two whole, recently heard voices at least `dial` likely one person, never two
        heard at once on one Phone nor two named; gives each join as the voice joined, the one it joined, the chance."""
        joins: list[tuple[int, int, float | None]] = []
        rooms = self._rooms_so_far()
        while True:
            whole = [
                (voice, one)
                for voice, one in self._voices.items()
                if one.summed is not None and one.seconds >= WHOLE_VOICE_SECONDS
            ]
            pairs = [
                (numbers.chance(voice_vs_voice(mine.heard(), theirs.heard(), rooms)), one, other)
                for one, mine in whole
                for other, theirs in whole
                if one < other
                and not (one in self._names and other in self._names)
                and min((mine, theirs), key=lambda voice: voice.seconds).last_end >= now - RECENT_SECONDS
                and not mine.clashes(theirs)
            ]
            chance, one, other = max(pairs, default=(-np.inf, 0, 0))
            if chance < dial:
                return joins
            joins.append((*self._joined(one, other), chance))

    def name(self, voice: int, name: str) -> list[tuple[int, int, float | None]]:
        """Gives `voice`, one not joined, the Voice name `name`, joining any other voice of that name with it and giving
        each join with no chance. A name of nothing but spaces names nobody."""
        if not name.strip():
            return []
        joins: list[tuple[int, int, float | None]] = []
        for other in [other for other, given in self._names.items() if _compared(given) == _compared(name)]:
            if other != voice:
                joins.append((*self._joined(voice, other), None))
                voice = joins[-1][1]
        was = _compared(self._names.get(voice, name))
        if was != _compared(name) and (renamed := self._kept.pop(was, None)):
            # A name put right: the same Remembered voice, unless the new name has one.
            self._kept.setdefault(_compared(name), _renamed(renamed, name))
            if (given := self._remembered.pop(was, None)) is not None:
                self._remembered.setdefault(_compared(name), _renamed(given, name))
        self._names[voice] = name.strip()
        self._recognised.discard(voice)
        self._unkept.discard(voice)
        return joins

    def changed_elsewhere(self, voice_id: str, voice: RememberedVoice | None) -> None:
        """Follows a change made elsewhere to the Remembered voice whose id is `voice_id`: forgotten if `voice` is None,
        so no longer recognised or kept, or else now `voice`, its voices taking its name."""
        was = next((name for name, kept in self._kept.items() if kept.id == voice_id), None)
        if was is None:
            # This session no longer keeps it, so has nothing to follow.
            return
        del self._kept[was]
        given = self._remembered.pop(was, None)
        holding = [number for number, name in self._names.items() if _compared(name) == was]
        if voice is None:
            self._recognised.difference_update(holding)
            self._unkept.update(holding)
            return
        self._kept[_compared(voice.name)] = voice
        if given is not None:
            self._remembered[_compared(voice.name)] = voice
        for number in holding:
            self._names[number] = voice.name

    def recognise(self) -> list[tuple[int, str, float]]:
        """Names each voice with no name as the Remembered voice it is likeliest, at the Recognising line, each name on
        one voice at a time, and gives each voice so named with the name and how alike they were."""
        taken = {_compared(name) for name in self._names.values()}
        pairs = sorted(
            (
                (_likeness(summed, np.array(remembered.voiceprint.values)), voice, remembered.name)
                for voice in self._changed
                if voice in self._voices
                and voice not in self._names
                and (summed := self._voices[voice].summed) is not None
                for remembered in self._remembered.values()
                if _compared(remembered.name) not in taken
            ),
            reverse=True,
        )
        self._changed.clear()
        recognised = []
        for likeness, voice, name in pairs:
            if likeness >= RECOGNISING_LINE and voice not in self._names and _compared(name) not in taken:
                self._names[voice] = name
                self._recognised.add(voice)
                taken.add(_compared(name))
                recognised.append((voice, name, likeness))
        return recognised

    def named(self) -> dict[int, str]:
        """Each named voice's Voice name, by the voice."""
        return dict(self._names)

    def remembered(self) -> tuple[RememberedVoice, ...]:
        """The Group's Remembered voices to keep now: those given at the start, in order, each refreshed by its voice,
        then each new name a person gave."""
        for voice, name in self._names.items():
            summed = self._voices[voice].summed
            if summed is None or voice in self._unkept:
                continue
            pooled = summed / np.linalg.norm(summed)
            given = self._remembered.get(_compared(name))
            if voice in self._recognised:
                # Only a Remembered voice given at the start is ever recognised.
                assert given is not None
                if _likeness(pooled, np.array(given.voiceprint.values)) < UPDATING_LINE:
                    continue
            if given is not None:
                # Half from the start-of-session copy at every keep, so refreshes don't compound in a session.
                start = np.array(given.voiceprint.values)
                pooled = (start / np.linalg.norm(start) + pooled) / 2
            kept = self._kept.get(_compared(name))
            # A Remembered voice keeps its id for good; a new one gets one never given before.
            voice_id = uuid.uuid4().hex if kept is None else kept.id
            self._kept[_compared(name)] = RememberedVoice(voice_id, name, Voiceprint(tuple(pooled.tolist())))
        return tuple(self._kept.values())

    def _joined(self, one: int, other: int) -> tuple[int, int]:
        """Joins the one of `one` and `other` holding less speech, or else the later made, into the other, and gives the
        voice joined and the one it joined. Its name goes with it, unless the other has one."""
        mine, theirs = self._voices[one].seconds, self._voices[other].seconds
        joined, into = (one, other) if mine < theirs or (mine == theirs and one > other) else (other, one)
        self._voices[into].take(self._voices.pop(joined))
        self._changed.add(into)
        if (name := self._names.pop(joined, None)) is not None and into not in self._names:
            self._names[into] = name
            if joined in self._recognised:
                self._recognised.add(into)
            if joined in self._unkept:
                self._unkept.add(into)
        self._recognised.discard(joined)
        self._unkept.discard(joined)
        return joined, into


@dataclass
class _Voice:
    """One voice's finished turns pooled: their Voiceprints, each scaled to a length of 1, summed, None before any;
    how many each Phone heard; how many seconds of speech they hold; when the last ended; and each as its Phone's name,
    start and end, in the order pooled."""

    summed: _Vector | None = None
    phones: collections.Counter[str] = field(default_factory=collections.Counter)
    seconds: float = 0.0
    last_end: float = -np.inf
    stretches: list[tuple[str, float, float]] = field(default_factory=list)

    def add(self, phone: str, voiceprint: _Vector, start: float, end: float) -> None:
        self.summed = voiceprint.copy() if self.summed is None else self.summed + voiceprint
        self.phones[phone] += 1
        self.seconds += end - start
        self.last_end = max(self.last_end, end)
        self.stretches.append((phone, start, end))

    def clashes(self, other: "_Voice") -> bool:
        """Whether this voice and `other` were heard at the same moment on one Phone."""
        return any(
            phone == other_phone and min(end, other_end) > max(start, other_start)
            for phone, start, end in self.stretches
            for other_phone, other_start, other_end in other.stretches
        )

    def take(self, other: "_Voice") -> None:
        """Pools `other`'s turns into this voice's."""
        if other.summed is not None:
            self.summed = other.summed.copy() if self.summed is None else self.summed + other.summed
        self.phones += other.phones
        self.seconds += other.seconds
        self.last_end = max(self.last_end, other.last_end)
        self.stretches = sorted(self.stretches + other.stretches, key=lambda stretch: stretch[2])

    def heard(self) -> VoiceHeard:
        assert self.summed is not None, "a voice is heard once a turn is pooled"
        return VoiceHeard(self.summed, dict(self.phones), self.seconds, self.last_end)


@dataclass(frozen=True)
class _Sum:
    """Voiceprints' values summed, number by number, and how many were summed."""

    values: np.ndarray
    count: int

    @staticmethod
    def none() -> "_Sum":
        return _Sum(np.zeros(0), 0)

    def plus(self, values: np.ndarray, count: int) -> "_Sum":
        """This sum with `values`, a sum of `count` voiceprints, added."""
        return _Sum(values.copy() if not self.count else self.values + values, self.count + count)


def _renamed(voice: RememberedVoice, name: str) -> RememberedVoice:
    """The Remembered voice `voice`, the same voice by its id, under the Voice name `name`."""
    return RememberedVoice(voice.id, name.strip(), voice.voiceprint)


def _compared(name: str) -> str:
    """`name` as Voice names are compared: one name, whatever its capitals and its spaces at the ends."""
    return name.strip().casefold()


def _likeness(one: _Vector, other: _Vector) -> float:
    """How alike two voiceprints' values point, from -1 to 1: 1 for pointing the same way."""
    return float(one @ other / (np.linalg.norm(one) * np.linalg.norm(other)))
