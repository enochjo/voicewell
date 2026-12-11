"""Temporary voices, a part of the Transcript with an interface of its own: each voice's finished turns pooled, each
Phone's room, when two whole voices are joined, and every rule about Voice names and the Group's Remembered voices, in
one place (ADR 167, spec #470). Which voice each turn is, the speaker scorer decides (spec #709)."""

import collections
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

# A voice takes the Voice name of the Group's Remembered voice its pooled Voiceprint is likeliest, once at least this
# like it. Chosen by the owner from full Bench runs (#485), Named right / Named wrong:
# 0.42 gave 50.2% / 29.9%, 0.50 gave 54.8% / 14.4%, 0.80 gave 11.5% / 8.1% (in bench/runs/,
# 2026-12-04-060937-tune485-line042, -061017-tune485-line050 and -073458-tune485-line080). The 0.5% Named wrong target isn't met: Named wrong also counts
# words hearing credited to a voice that isn't their speaker's, once that voice is named, so it can't fall far while
# anyone is named. The Bench's two known biases pull opposite ways: a run's Group is bigger than a real one, so more
# people to mistake someone for; and its returning speech is from the same day, so a voice changes less than between
# real sessions.
RECOGNISING_LINE = 0.50
# A voice recognised by sound refreshes its Remembered voice only while its pooled Voiceprint is at least this like it,
# so one wrong match doesn't change who it sounds like: where about 1 in 1,000 comparisons of two strangers' pooled
# voices pass, never below the Recognising line (docs/research/updating-line.md, #486). Redone only if the voiceprint
# model changes.
UPDATING_LINE = 0.63

type _Vector = npt.NDArray[np.float64]


@dataclass(frozen=True)
class RememberedVoice:
    """One person the session's Group remembers: their Voice name, and the Voiceprint pooled from their speech."""

    name: str
    voiceprint: Voiceprint


class TemporaryVoices:
    """The Temporary voices made so far, each numbered from 1 in the order made, with its finished turns' Voiceprints
    pooled, each scaled to a length of 1 and summed, so a voice's grows steadier the more its person talks; until it is
    joined into another, as `join` says. Each Phone's room is the mean of every finished turn's Voiceprint it heard, so
    scaled, whoever's, once it heard a few.

    A voice may be given a Voice name. Two names are one name when they differ only in capitals and spaces at the ends:
    one name is one person, so a name given to a voice while another has it joins the two, however unalike they sound.
    A joined voice's name goes with it. The session's Group's Remembered voices, `remembered`, are kept as they were,
    each voice a person named added, or refreshing the Remembered voice of its name, and a name once kept stays kept.

    A voice with no name is recognised as one of `remembered` by its sound, as `recognise` says, and keeps that name
    unless a person gives it another; a voice recognised refreshes its Remembered voice only while at least
    UPDATING_LINE like it, and a voice recognised and then given another name leaves it as it was.
    """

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
        """A beat's `turns`, those still going, each with the voice it `had` so far, None for none, grouped with the
        voices so far as the speaker scorer, with its learned `numbers`, groups them at the join dial, `dial`. Gives,
        for each turn, its voice, and the likeliest chance it was given against a voice and against another Phone's
        turn, each None if it was asked against none; and the voices made here. A group with no voice keeps the voice
        its longest turn had, if that has no turn pooled yet and no other group took it, so a turn going on isn't given
        a new voice at every beat; else it starts one. Fitting, replays and the live app group turns by this alone."""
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
        """Joins every two whole voices the voice-vs-voice question, with its learned `numbers`, finds at least `dial`
        likely the same person, the likeliest two first, and gives each join as the voice joined, the voice it was
        joined into and that chance, in the order joined. Two voices are asked only once each holds at least
        WHOLE_VOICE_SECONDS of speech, counted across Phones, and only while the smaller has spoken within
        RECENT_SECONDS before `now`, on the session's clock; and never two heard at the same moment on one Phone, nor
        two with Voice names of their own. Of two voices, the one holding less speech is joined into the other, so the
        fewest lines change voice. A joined voice's turns are pooled into the other's, and it is given no more turns."""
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
        """Gives `voice`, one not joined, the Voice name `name`, but for spaces at its ends; another voice with that
        name is joined with it, given as `join` gives it, with no likeness, as it is joined by its name. A name of
        nothing but spaces names nobody."""
        if not name.strip():
            return []
        joins: list[tuple[int, int, float | None]] = []
        for other in [other for other, given in self._names.items() if _compared(given) == _compared(name)]:
            if other != voice:
                joins.append((*self._joined(voice, other), None))
                voice = joins[-1][1]
        if voice in self._recognised and _compared(self._names[voice]) != _compared(name):
            # A correction: the voice was never the person first matched, so their Remembered voice is left as it was.
            was = _compared(self._names[voice])
            self._kept[was] = self._remembered[was]
        self._names[voice] = name.strip()
        self._recognised.discard(voice)
        return joins

    def recognise(self) -> list[tuple[int, str, float]]:
        """Compares each voice with no name whose pooled Voiceprint changed since last compared with the Group's
        Remembered voices as given at the start of the session, those whose name no voice has, and names it as the
        likeliest if at least RECOGNISING_LINE like it. The likeliest voice and Remembered voice of all are matched
        first, then the likeliest of the rest, so each Remembered voice names one voice at a time; and gives each voice
        so named, with the name and how alike they were."""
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
        """The session's Group's Remembered voices as they are to be kept now: as given at the start of the session, in
        order, each refreshed by the voice of its name, once it has a turn pooled, if a person named it or it is
        recognised and at least UPDATING_LINE like it, as half the Remembered voice as given at the start and half the
        voice's pooled Voiceprint, each scaled to a length of 1; then each new name a person gave, with the voice's
        pooled Voiceprint, scaled to a length of 1. A name named in the session and then given up stays as it was last
        kept."""
        for voice, name in self._names.items():
            summed = self._voices[voice].summed
            if summed is None:
                continue
            pooled = summed / np.linalg.norm(summed)
            given = self._remembered.get(_compared(name))
            if voice in self._recognised:
                # A voice is only ever recognised as a Remembered voice given at the start (`recognise`).
                assert given is not None
                if _likeness(pooled, np.array(given.voiceprint.values)) < UPDATING_LINE:
                    continue
            if given is not None:
                # Half from the start-of-session copy at every keep, so refreshes don't compound in a session (#483).
                start = np.array(given.voiceprint.values)
                pooled = (start / np.linalg.norm(start) + pooled) / 2
            self._kept[_compared(name)] = RememberedVoice(name, Voiceprint(tuple(pooled.tolist())))
        return tuple(self._kept.values())

    def _joined(self, one: int, other: int) -> tuple[int, int]:
        """Joins `one` and `other`, the one holding less speech into the other, or of two holding as much, the later
        made into the earlier, and gives the voice joined and the one it was joined into. The joined voice's name goes
        with it, unless the other has one."""
        mine, theirs = self._voices[one].seconds, self._voices[other].seconds
        joined, into = (one, other) if mine < theirs or (mine == theirs and one > other) else (other, one)
        self._voices[into].take(self._voices.pop(joined))
        self._changed.add(into)
        if (name := self._names.pop(joined, None)) is not None and into not in self._names:
            self._names[into] = name
            if joined in self._recognised:
                self._recognised.add(into)
        self._recognised.discard(joined)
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


def _compared(name: str) -> str:
    """`name` as Voice names are compared: one name, whatever its capitals and its spaces at the ends (spec #470)."""
    return name.strip().casefold()


def _likeness(one: _Vector, other: _Vector) -> float:
    """How alike two voiceprints' values point, from -1 to 1: 1 for pointing the same way."""
    return float(one @ other / (np.linalg.norm(one) * np.linalg.norm(other)))
