"""The Hearing route's Moment labels. Every turn of a Test clip's Answer key is a Moment; a turn carrying none of the
turn labels is plain, whatever its room. Every Moment of a clip carries its room's labels. Each is worked out from the
Test clip set on every run, so none goes stale."""

from collections.abc import Callable
from dataclasses import dataclass

from voicewell.bench.hearing.clip_set import TestClip
from voicewell.bench.timed_turns import small_table, talked_over

# What the rest of the route reads; the plan check reads OFFERED.
__all__ = ["OFFERED", "labels_of"]


@dataclass(frozen=True)
class TurnLabel:
    """A label a turn carries by its own rule: whether the turn numbered `number` of `clip` carries it."""

    name: str
    carried_by: Callable[[TestClip, int], bool]


@dataclass(frozen=True)
class NoTurnLabel:
    """The label a turn carries when it carries no turn label."""

    name: str


@dataclass(frozen=True)
class RoomLabel:
    """A label every turn of a clip carries by its room's own settings: whether `clip`'s room carries it."""

    name: str
    carried_by: Callable[[TestClip], bool]


_TYPICAL_TABLES_MOST_PEOPLE = 10
_TYPICAL_TABLES_LONGEST_ECHO_SECONDS = 0.5
_TYPICAL_TABLES_MOST_OTHER_TABLES = 0
_FAR_METRES = 1.5
_JUST_JOINED_SECONDS = 10.0
_THERE_FROM_THE_START_SECONDS = 0.5


def _big_table(clip: TestClip) -> bool:
    """big table: more people sit at the table than ever sit at a Typical table, 10."""
    return clip.room.people > _TYPICAL_TABLES_MOST_PEOPLE


def _echoey_room(clip: TestClip) -> bool:
    """echoey room: the room echoes longer than a Typical table's ever does, 0.5 s."""
    return clip.room.reverberation_seconds > _TYPICAL_TABLES_LONGEST_ECHO_SECONDS


def _far_from_every_phone(clip: TestClip, number: int) -> bool:
    """far from every Phone: the talker's nearest Phone is 1.5 m or more away."""
    return dict(clip.nearest_phone_metres)[clip.answer_key[number].speaker] >= _FAR_METRES


def _new_voice(clip: TestClip, number: int) -> bool:
    """new voice: the talker's first turn in the clip."""
    speaker = clip.answer_key[number].speaker
    return all(turn.speaker != speaker for turn in clip.answer_key[:number])


def _noisy_room(clip: TestClip) -> bool:
    """noisy room: other tables talk in the room, where a Typical table has none."""
    return clip.room.other_tables > _TYPICAL_TABLES_MOST_OTHER_TABLES


def _phone_just_joined(clip: TestClip, number: int) -> bool:
    """Phone just joined: a Phone joined in the 10 s before the turn starts, or during it, its join read on the first
    Phone's clock, as the Answer key is. Phones there by 0.5 s were there from the start, so joined nobody's turn."""
    turn = clip.answer_key[number]
    # Its tap moved from its own clock to the first Phone's: 1,191 turns of the 210 Test clips (#786), not 1,211.
    joins = [(phone.taps_at_own_clock - phone.clock_offset) / (1 + phone.drift_ppm / 1e6) for phone in clip.phones]
    return any(
        turn.start_s - _JUST_JOINED_SECONDS <= joined <= turn.end_s
        for joined in joins
        if joined > _THERE_FROM_THE_START_SECONDS
    )


def _short_reply(clip: TestClip, number: int) -> bool:
    """short reply: a turn lasting 1 s or less, whatever its words."""
    return clip.answer_key[number].short_reply


def _small_table(clip: TestClip) -> bool:
    """small table: 2 to 4 people sit at the table, one of whom says over half of all the talk, in seconds; a Typical
    table that does so carries it too."""
    return small_table(clip.room.people, ((turn.speaker, turn.end_s - turn.start_s) for turn in clip.answer_key))


def _talked_over(clip: TestClip, number: int) -> bool:
    """talked over: a turn lasting over 1 s, at least half of whose words share some time with another talker's turn
    of over 1 s. A word merely touching that turn's start or end shares no time; nobody talks over themselves."""
    return talked_over(clip.answer_key, number)


_LABELS = (
    RoomLabel("big table", _big_table),
    RoomLabel("echoey room", _echoey_room),
    TurnLabel("far from every Phone", _far_from_every_phone),
    TurnLabel("new voice", _new_voice),
    RoomLabel("noisy room", _noisy_room),
    TurnLabel("Phone just joined", _phone_just_joined),
    # plain: a turn carrying none of the turn labels, the control every reading shows beside its pick.
    NoTurnLabel("plain"),
    TurnLabel("short reply", _short_reply),
    RoomLabel("small table", _small_table),
    TurnLabel("talked over", _talked_over),
)

# Every label, by its name.
OFFERED = {label.name: label for label in _LABELS}


def labels_of(clip: TestClip) -> tuple[frozenset[str], ...]:
    """The labels each turn of `clip` carries, in Answer key order."""
    turn_labels = [label for label in _LABELS if isinstance(label, TurnLabel)]
    plain = [label.name for label in _LABELS if isinstance(label, NoTurnLabel)]
    room = frozenset(label.name for label in _LABELS if isinstance(label, RoomLabel) and label.carried_by(clip))
    carried = [
        frozenset(label.name for label in turn_labels if label.carried_by(clip, number))
        for number in range(len(clip.answer_key))
    ]
    return tuple((labels or frozenset(plain)) | room for labels in carried)
