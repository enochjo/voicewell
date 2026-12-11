"""Temporary voices, a part of the Transcript with an interface of its own: who a turn's Voiceprint sounds like, how
alike two voices are, how a voice's turns are pooled, when two voices are joined, the Same-voice line and the Joining
line, and every rule about Voice names and the Group's Remembered voices, in one place (ADR 121, spec #470)."""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np

from voicewell.hearing import Voiceprint

# A Voiceprint sounds like a voice whose pooled Voiceprint is at least this like it, as a likeness from -1 to 1, higher
# the likelier both are one person's. A starting value, to be tuned: the likeness at which 1 in 500 comparisons of a
# stretch with someone else's 5 s voice sample passes (docs/research/voiceprint-models-on-test-clips.md); here a turn
# is compared with a voice's pooled turns.
SAME_VOICE_LINE = 0.38
# Two voices are joined into one once their pooled Voiceprints are at least this alike: clearly alike, by a line
# stricter than the Same-voice line, since joining changes the voice of Saved lines already shown. Tuned on the Tuning
# clip set against the headline, voice changes and short-reply credit: the starting value, kept (ADR 121, #429).
JOINING_LINE = 0.42
# A voice takes the Voice name of the Group's Remembered voice its pooled Voiceprint is likeliest, once at least this
# like it, never below the Same-voice line. Chosen by the owner from full Bench runs (#485), Named right / Named wrong:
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
# The Correction pass credits two voices' recent lines to one once their Room-removed likeness is at least this: each
# voice's pooled Voiceprint with the average Voiceprint of each Phone it was heard on taken out. The best of 0.25, 0.30
# and 0.35 replayed in hindsight on the Quick look's clips, the only signal that helped every Scenario
# (docs/research/hindsight-same-person.md, #529); kept after the pass replayed clips 4 to 12 of each Scenario, where
# 0.20 and 0.30 both did worse (#536).
ROOM_REMOVED_LINE = 0.25
# A voice's Room-removed Voiceprint shorter than this, as a sum of Voiceprints each of length 1, holds nothing but
# rounding: the voice was heard only where nobody else was, so it is compared with no other.
NOTHING_LEFT = 1e-6


@dataclass(frozen=True)
class RememberedVoice:
    """One person the session's Group remembers: their Voice name, and the Voiceprint pooled from their speech."""

    name: str
    voiceprint: Voiceprint


class TemporaryVoices:
    """The Temporary voices credited so far, each numbered from 1 in the order made, with its turns' Voiceprints pooled,
    each counting as much as any other however loud, so a voice's grows steadier the more its person talks; until it
    is joined into another; two voices are joined once their pooled Voiceprints are at least `joining_line` alike,
    in a session the Joining line, JOINING_LINE, unless each has a Voice name of its own.

    A voice may be given a Voice name. Two names are one name when they differ only in capitals and spaces at the ends:
    one name is one person, so a name given to a voice while another has it joins the two, however unalike they sound.
    A joined voice's name goes with it. The session's Group's Remembered voices, `remembered`, are kept as they were,
    each voice a person named added, or refreshing the Remembered voice of its name, and a name once kept stays kept.

    A voice with no name is recognised as one of `remembered` by its sound, as `recognise` says, and keeps that name
    unless a person gives it another; a voice recognised refreshes its Remembered voice only while at least
    UPDATING_LINE like it, and a voice recognised and then given another name leaves it as it was.
    """

    def __init__(self, joining_line: float, remembered: Sequence[RememberedVoice]) -> None:
        self._joining_line = joining_line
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
        # Each voice's pooled Voiceprint: its turns' Voiceprints, each scaled to a length of 1, summed; and how many
        # turns it pooled. A voice joined into another has neither.
        self._pooled: dict[int, tuple[float, ...]] = {}
        self._turns: dict[int, int] = {}
        self._made = 0
        # Each voice's turns' Voiceprints, so scaled, summed by the Phone each was heard on, with how many; and each
        # Phone's, of every voice's turns heard on it: the Phone's room, as its average Voiceprint so far.
        self._by_phone: dict[int, dict[str, _Sum]] = {}
        self._rooms: dict[str, _Sum] = {}
        # Each voice's Room-removed Voiceprint that has anything left, scaled to a length of 1, a row each, and the
        # voices in the order of the rows: worked out once a Beat, when first asked for since a turn was credited.
        self._room_removed_cache: tuple[list[int], np.ndarray] | None = None

    def sounds_like(self, voiceprint: Voiceprint) -> int | None:
        """The voice whose pooled Voiceprint is likeliest `voiceprint`, if at least SAME_VOICE_LINE like it; else
        None."""
        return self._sounds_like(voiceprint)[0]

    def _sounds_like(self, voiceprint: Voiceprint) -> tuple[int | None, float | None]:
        """The voice `sounds_like` gives, and how like `voiceprint` the likeliest voice is, None with no voice yet."""
        likenesses = {voice: _likeness(voiceprint.values, pooled) for voice, pooled in self._pooled.items()}
        likeliest = max(likenesses, key=lambda voice: likenesses[voice], default=None)
        if likeliest is None:
            return None, None
        return (likeliest if _one_persons(likenesses[likeliest]) else None), likenesses[likeliest]

    def credit(self, voiceprint: Voiceprint, phone: str) -> tuple[int, float | None]:
        """The voice a turn sounding like `voiceprint`, heard on the Phone named `phone`, is credited to, the one it
        sounds like or else a new one, its voiceprint pooled into the voice's; and how like it the likeliest voice
        before was, None if there was none."""
        voice, likeness = self._sounds_like(voiceprint)
        if voice is None:
            self._made += 1
            voice = self._made
            self._pooled[voice] = (0.0,) * len(voiceprint.values)
            self._turns[voice] = 0
            self._by_phone[voice] = {}
        scaled = np.array(_scaled(voiceprint.values))
        self._room_removed_cache = None
        self._pooled[voice] = tuple((np.array(self._pooled[voice]) + scaled).tolist())
        self._turns[voice] += 1
        self._changed.add(voice)
        by_phone = self._by_phone[voice]
        by_phone[phone] = by_phone.get(phone, _Sum.none()).plus(scaled, 1)
        self._rooms[phone] = self._rooms.get(phone, _Sum.none()).plus(scaled, 1)
        return voice, likeness

    def in_hindsight(self) -> dict[int, int]:
        """Each voice, by the voice the Correction pass credits its recent lines to: of the voices at least
        ROOM_REMOVED_LINE alike by Room-removed likeness, the likeliest two first, but never two of different Voice
        names, the first made, so a person's lines go to their first voice and stay there as more join it. A voice
        alike none is its own."""
        voices, removed = self._room_removed_voiceprints()
        likenesses = removed @ removed.T
        ones, others = np.nonzero(np.triu(likenesses >= ROOM_REMOVED_LINE, 1))
        # The likeliest pair first, and of pairs as alike, the later voices first, as sorting the pairs reversed did.
        order = np.lexsort((-others, -ones, -likenesses[ones, others]))
        pairs = [(voices[ones[at]], voices[others[at]]) for at in order]
        # Each voice's group, as the list of its voices, shared by every voice in it.
        groups = {voice: [voice] for voice in self._pooled}
        for one, other in pairs:
            if groups[one] is groups[other]:
                continue
            names = {_compared(self._names[voice]) for voice in groups[one] + groups[other] if voice in self._names}
            if len(names) > 1:
                continue
            groups[one].extend(groups[other])
            for voice in groups[other]:
                groups[voice] = groups[one]
        return {voice: min(group) for voice, group in groups.items()}

    def sounds_like_with_rooms_removed(self, turns: Sequence[tuple[Voiceprint, str]]) -> tuple[int, float] | None:
        """The voice whose Room-removed Voiceprint is likeliest that of `turns`, each a turn's Voiceprint and the
        Phone it was heard on, its room taken out, with how alike, if at least ROOM_REMOVED_LINE; else None, as for
        turns with nothing left once their rooms are taken out, or with none on a Phone whose room is known, as
        `_minus_rooms` leaves the rest out."""
        removed = self._minus_rooms((phone, np.array(_scaled(voiceprint.values)), 1) for voiceprint, phone in turns)
        length = float(np.linalg.norm(removed))
        voices, theirs = self._room_removed_voiceprints()
        if length <= NOTHING_LEFT or not voices:
            return None
        likenesses = theirs @ (removed / length)
        likeliest = int(np.argmax(likenesses))
        likeness = float(likenesses[likeliest])
        return (voices[likeliest], likeness) if likeness >= ROOM_REMOVED_LINE else None

    def room_removed_likeness(self, one: int, other: int) -> float | None:
        """How alike the Room-removed Voiceprints of `one` and `other` are, as `in_hindsight` compares them, or None if
        either has nothing left once its rooms are taken out."""
        voices, removed = self._room_removed_voiceprints()
        if one not in voices or other not in voices:
            return None
        return float(removed[voices.index(one)] @ removed[voices.index(other)])

    def _room_removed_voiceprints(self) -> tuple[list[int], np.ndarray]:
        """Each voice's pooled Voiceprint with the room of each Phone it was heard on taken out, as many times as it
        was heard there, scaled to a length of 1, a row each, and the voices in the order of the rows, in the order
        made; but a voice heard only where nobody else was, with nothing left once its rooms are taken out."""
        if self._room_removed_cache is None:
            voices = list(self._pooled)
            removed = np.array(
                [
                    self._minus_rooms((phone, mine.values, mine.count) for phone, mine in self._by_phone[voice].items())
                    for voice in voices
                ]
                or np.zeros((0, 0))
            )
            lengths = np.linalg.norm(removed, axis=1)
            left = lengths > NOTHING_LEFT
            self._room_removed_cache = (
                [voice for voice, kept in zip(voices, left, strict=True) if kept],
                removed[left] / lengths[left, None],
            )
        return self._room_removed_cache

    def _minus_rooms(self, heard: Iterable[tuple[str, np.ndarray, int]]) -> np.ndarray:
        """The sum of `heard`, each the name of a Phone and the sum of `count` Voiceprints heard on it, each scaled,
        with that Phone's room taken out `count` times, leaving out each of a Phone whose room isn't known."""
        width = next((len(room.values) for room in self._rooms.values()), 0)
        removed = np.zeros(width)
        for phone, values, count in heard:
            # A Phone whose every turn was credited by Louder twin has no room, and its sum whole would bring the
            # room's sound back in (#521, #690).
            if (room := self._rooms.get(phone)) is not None:
                removed += values - count * room.values / room.count
        return removed

    def turns(self, voice: int) -> int:
        """How many turns `voice`, one credited and not joined, is pooled from."""
        return self._turns[voice]

    def __contains__(self, voice: int) -> bool:
        """Whether `voice` is one credited so far and not joined into another."""
        return voice in self._pooled

    def join(self) -> list[tuple[int, int, float | None]]:
        """Joins every two voices whose pooled Voiceprints are at least its Joining line alike, but two with Voice
        names of their own, the likeliest two first, and gives each join as the voice joined, the voice it was joined
        into and how alike they were, in the order joined. Of two voices, the one pooled from fewer turns is joined into the other, or
        of two pooled from as many, the later made into the earlier, so the fewest lines change voice. A joined voice's
        turns are pooled into the other's, and it is credited no more."""
        joins: list[tuple[int, int, float | None]] = []
        while True:
            pairs = [
                (_likeness(self._pooled[one], self._pooled[other]), one, other)
                for one in self._pooled
                for other in self._pooled
                if one < other and not (one in self._names and other in self._names)
            ]
            likeness, one, other = max(pairs, default=(-math.inf, 0, 0))
            if likeness < self._joining_line:
                return joins
            joins.append((*self._joined(one, other), likeness))

    def name(self, voice: int, name: str) -> list[tuple[int, int, float | None]]:
        """Gives `voice`, one credited and not joined, the Voice name `name`, but for spaces at its ends; another voice
        with that name is joined with it, given as `join` gives it, with no likeness, as it is joined by its name. A
        name of nothing but spaces names nobody."""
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
                (_likeness(self._pooled[voice], remembered.voiceprint.values), voice, remembered.name)
                for voice in self._changed
                if voice in self._pooled and voice not in self._names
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
        order, each refreshed by the voice of its name, if a person named it or it is recognised and at least
        UPDATING_LINE like it, as half the Remembered voice as given at the start and half the voice's pooled
        Voiceprint, each scaled to a length of 1; then each new name a person gave, with the voice's pooled Voiceprint,
        scaled to a length of 1. A name named in the session and then given up stays as it was last kept."""
        for voice, name in self._names.items():
            pooled = _scaled(self._pooled[voice])
            given = self._remembered.get(_compared(name))
            if voice in self._recognised:
                # A voice is only ever recognised as a Remembered voice given at the start (`recognise`).
                assert given is not None
                if _likeness(pooled, given.voiceprint.values) < UPDATING_LINE:
                    continue
            if given is not None:
                # Half from the start-of-session copy at every keep, so refreshes don't compound in a session (#483).
                pooled = tuple((a + b) / 2 for a, b in zip(_scaled(given.voiceprint.values), pooled, strict=True))
            self._kept[_compared(name)] = RememberedVoice(name, Voiceprint(pooled))
        return tuple(self._kept.values())

    def _joined(self, one: int, other: int) -> tuple[int, int]:
        """Joins `one` and `other`, as `join` says, and gives the voice joined and the one it was joined into. The
        joined voice's name goes with it, unless the other has one."""
        joined, into = (one, other) if self._turns[one] < self._turns[other] else (other, one)
        self._room_removed_cache = None
        self._pooled[into] = tuple(a + b for a, b in zip(self._pooled[into], self._pooled.pop(joined), strict=True))
        self._turns[into] += self._turns.pop(joined)
        self._changed.add(into)
        by_phone = self._by_phone[into]
        for phone, theirs in self._by_phone.pop(joined).items():
            by_phone[phone] = by_phone.get(phone, _Sum.none()).plus(theirs.values, theirs.count)
        if (name := self._names.pop(joined, None)) is not None and into not in self._names:
            self._names[into] = name
            if joined in self._recognised:
                self._recognised.add(into)
        self._recognised.discard(joined)
        return joined, into

    @staticmethod
    def new_people[T](turns: Sequence[tuple[T, Voiceprint]]) -> list[T]:
        """Of `turns`, each something of the caller's with its Voiceprint, of turns that sound like no voice, in order,
        those each of a new person's: those not SAME_VOICE_LINE like any before it that is."""
        firsts: list[tuple[float, ...]] = []
        new = []
        for turn, voiceprint in turns:
            if not any(_one_persons(_likeness(voiceprint.values, first)) for first in firsts):
                firsts.append(voiceprint.values)
                new.append(turn)
        return new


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


def _scaled(values: Sequence[float]) -> tuple[float, ...]:
    """`values` scaled to a length of 1."""
    length = math.sqrt(sum(value * value for value in values))
    return tuple(value / length for value in values)


def _one_persons(likeness: float) -> bool:
    """Whether two voiceprints this alike are taken for one person's: the one place SAME_VOICE_LINE is applied."""
    return likeness >= SAME_VOICE_LINE


def _likeness(one: Sequence[float], other: Sequence[float]) -> float:
    """How alike two voiceprints' values point, from -1 to 1: 1 for pointing the same way."""
    dot = sum(a * b for a, b in zip(one, other, strict=True))
    return dot / math.sqrt(sum(a * a for a in one) * sum(b * b for b in other))
