"""The speaker scorer: asks of two stretches of speech "were these said by the same person?", answered with a chance,
and groups each beat's turns into Temporary voices by it. Fitting, replays and the live app all ask it the same way, so
it is taught exactly what it is asked."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

__all__ = [
    "RECENT_SECONDS",
    "WHOLE_VOICE_SECONDS",
    "SpeakerScorerNumbers",
    "TurnHeard",
    "VoiceHeard",
    "VoiceVsVoiceNumbers",
    "group",
    "rooms_of",
    "turn_vs_turn",
    "turn_vs_voice",
    "voice_vs_voice",
]

# Two whole voices are asked whether they are one person only once each holds this many seconds of speech, across
# Phones (prototype #704: below it, a small voice fools the question).
WHOLE_VOICE_SECONDS = 10.0
# ...and only while the smaller of the two has spoken in this many seconds, so lines read long ago don't change name
# (#704: 9 in 10 renamed lines move within 7 s of ending).
RECENT_SECONDS = 15.0
# The shortest stretch the scorer weighs a length by, in seconds, and the shortest a same-moment overlap is shared of:
# shorter stretches are weighed as this long (prototype #701).
SHORTEST_SECONDS = 0.05

type Vector = npt.NDArray[np.float64]


@dataclass(frozen=True)
class TurnHeard:
    """One Diarizer turn as the scorer hears it: the Phone that heard it, by name, when it was said from `start` to
    `end` on the session's clock, its voiceprint scaled to a length of 1, and the Diarizer's chance that someone else
    talks too over it: the mean, over its frames, of the second-likeliest speaker's chance."""

    phone: str
    start: float
    end: float
    voiceprint: Vector
    someone_else: float

    @property
    def seconds(self) -> float:
        return self.end - self.start


@dataclass(frozen=True)
class VoiceHeard:
    """A Temporary voice so far as the scorer hears it: its finished turns' voiceprints, each scaled to a length of 1,
    summed; how many of them each Phone heard, by its name; how many seconds of speech they hold; and when the last
    ended, on the session's clock."""

    summed: Vector
    phones: Mapping[str, int]
    seconds: float
    last_end: float


# Each Phone's room, by its name: what its microphone and spot in the room colour every voice with.
type Rooms = Mapping[str, Vector]

# A Phone's room is known once it heard this many finished turns: a room of fewer is mostly the person asked about.
# Refitting with 3 and with 6 left the scorer's AUC and honesty on the settings meetings unchanged from 1.
ROOM_TURNS = 3


@dataclass(frozen=True)
class SpeakerScorerNumbers:
    """The speaker scorer's learned numbers: a starting point and one weight per input, in the input's own units."""

    start: float
    room_removed_likeness: float
    log_seconds_since: float
    someone_else_talking: float
    same_moment: float
    overlap: float
    log_shorter_seconds: float
    likeness_by_seconds_since: float
    likeness_by_someone_else: float

    def chance(self, inputs: Vector) -> float:
        """The chance two stretches, with the scorer's `inputs` for them, are one person's."""
        weights = np.array(
            [
                self.room_removed_likeness,
                self.log_seconds_since,
                self.someone_else_talking,
                self.same_moment,
                self.overlap,
                self.log_shorter_seconds,
                self.likeness_by_seconds_since,
                self.likeness_by_someone_else,
            ]
        )
        return 1 / (1 + math.exp(-(self.start + float(inputs @ weights))))


@dataclass(frozen=True)
class VoiceVsVoiceNumbers:
    """The learned numbers for whether two whole voices are one person: a starting point and one weight on how alike
    they sound."""

    start: float
    room_removed_likeness: float

    def chance(self, likeness: float) -> float:
        """The chance two whole voices, `likeness` alike, are one person's."""
        return 1 / (1 + math.exp(-(self.start + self.room_removed_likeness * likeness)))


def rooms_of(heard: Mapping[str, tuple[Vector, int]]) -> dict[str, Vector]:
    """Each Phone's room, by its name, from `heard`: its finished turns' voiceprints, each scaled to a length of 1,
    summed, and how many. A Phone that heard too few turns has no room yet."""
    return {phone: summed / count for phone, (summed, count) in heard.items() if count >= ROOM_TURNS}


def turn_vs_voice(turn: TurnHeard, voice: VoiceHeard, rooms: Rooms) -> Vector:
    """The scorer's inputs for whether `turn` was said by `voice`, each Phone's room in `rooms` taken out once every
    Phone either was heard on has one."""
    likeness = _likeness(turn.voiceprint, voice.summed)
    if turn.phone in rooms and all(phone in rooms for phone in voice.phones):
        likeness = _likeness(turn.voiceprint - rooms[turn.phone], _room_removed(voice, rooms), likeness)
    since = math.log1p(max(0.0, turn.start - voice.last_end))
    shorter = math.log(max(min(turn.seconds, voice.seconds), SHORTEST_SECONDS))
    return _inputs(likeness, since, turn.someone_else, 0.0, 0.0, shorter)


def turn_vs_turn(one: TurnHeard, other: TurnHeard, rooms: Rooms) -> Vector:
    """The scorer's inputs for whether two turns heard on two Phones at the same moment are one person's, each Phone's
    room in `rooms` taken out once both Phones have one."""
    likeness = _likeness(one.voiceprint, other.voiceprint)
    if one.phone in rooms and other.phone in rooms:
        likeness = _likeness(one.voiceprint - rooms[one.phone], other.voiceprint - rooms[other.phone], likeness)
    shorter = max(min(one.seconds, other.seconds), SHORTEST_SECONDS)
    overlap = max(0.0, min(one.end, other.end) - max(one.start, other.start)) / shorter
    someone_else = max(one.someone_else, other.someone_else)
    return _inputs(likeness, 0.0, someone_else, 1.0, overlap, math.log(shorter))


def voice_vs_voice(one: VoiceHeard, other: VoiceHeard, rooms: Rooms) -> float:
    """How alike two whole voices sound, each Phone's room in `rooms` taken out once every Phone either was heard on
    has one."""
    likeness = _likeness(one.summed, other.summed)
    if all(phone in rooms for phone in [*one.phones, *other.phones]):
        likeness = _likeness(_room_removed(one, rooms), _room_removed(other, rooms), likeness)
    return likeness


def group(
    turns: Sequence[TurnHeard],
    voices: Mapping[int, tuple[VoiceHeard, Sequence[tuple[str, float, float]]]],
    rooms: Rooms,
    numbers: SpeakerScorerNumbers,
    dial: float,
) -> list[tuple[int | None, int, float | None, float | None]]:
    """Groups a beat's `turns` with `voices` so far, at a chance of at least `dial`, never into two voices or two turns
    one Phone heard at once. Gives each turn its voice or None, its group, and its likeliest chances or None."""
    numbered = list(voices)
    links: list[tuple[float, int, int]] = []
    for at, turn in enumerate(turns):
        for place, voice in enumerate(numbered):
            links.append((numbers.chance(turn_vs_voice(turn, voices[voice][0], rooms)), at, len(turns) + place))
        for later_at in range(at + 1, len(turns)):
            later = turns[later_at]
            if later.phone != turn.phone and min(turn.end, later.end) > max(turn.start, later.start):
                links.append((numbers.chance(turn_vs_turn(turn, later, rooms)), at, later_at))
    likeliest: tuple[dict[int, float], dict[int, float]] = ({}, {})
    for chance, one, other in links:
        against = likeliest[0] if other >= len(turns) else likeliest[1]
        for side in (one, other):
            against[side] = max(chance, against.get(side, 0.0))
    root = list(range(len(turns) + len(numbered)))
    members = {side: [side] for side in root}

    def heard(side: int) -> list[tuple[str, float, float]]:
        if side < len(turns):
            return [(turns[side].phone, turns[side].start, turns[side].end)]
        return list(voices[numbered[side - len(turns)]][1])

    for chance, one, other in sorted(links, key=lambda link: -link[0]):
        if chance < dial:
            break
        mine, theirs = root[one], root[other]
        if mine == theirs or sum(side >= len(turns) for side in members[mine] + members[theirs]) > 1:
            continue
        ours = [stretch for side in members[mine] for stretch in heard(side)]
        clash = any(
            phone == other_phone and min(end, other_end) > max(start, other_start)
            for side in members[theirs]
            for other_phone, other_start, other_end in heard(side)
            for phone, start, end in ours
        )
        if clash:
            continue
        for side in members[theirs]:
            root[side] = mine
        members[mine] += members.pop(theirs)
    return [
        (
            next((numbered[side - len(turns)] for side in members[root[at]] if side >= len(turns)), None),
            root[at],
            likeliest[0].get(at),
            likeliest[1].get(at),
        )
        for at in range(len(turns))
    ]


def _room_removed(voice: VoiceHeard, rooms: Rooms) -> Vector:
    """`voice`'s pooled voiceprint with each of its turns' Phone's room, in `rooms`, taken out."""
    removed = voice.summed.copy()
    for phone, count in voice.phones.items():
        removed -= count * rooms[phone]
    return removed


def _inputs(likeness: float, since: float, someone_else: float, job: float, overlap: float, shorter: float) -> Vector:
    return np.array([likeness, since, someone_else, job, overlap, shorter, likeness * since, likeness * someone_else])


def _likeness(one: Vector, other: Vector, otherwise: float = 0.0) -> float:
    """How alike two voiceprints point, from -1 to 1; `otherwise` if either is nothing."""
    lengths = float(np.linalg.norm(one) * np.linalg.norm(other))
    return float(one @ other) / lengths if lengths > 1e-9 else otherwise
