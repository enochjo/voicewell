"""What a Test clip set is made from and holds: Scenarios' recipes, Source meetings' turns, and Answer keys."""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

# The rate of a Source meeting's speech, as AMI's headsets recorded it, in samples a second.
SOURCE_RATE = 16_000
# The rate every simulated Phone sends, in samples a second (ADR 67).
PHONE_RATE = 48_000

type Span = tuple[float, float]


@dataclass(frozen=True)
class Recipe:
    """Everything that decides one Scenario's Test clips but the composing code itself (ADR 22). Each `(low, high)` is
    the range a clip draws its own value from. Every value here is an unmeasured starting point (spec #58, ADR 61)."""

    # The Scenario's name, such as "Typical table".
    scenario: str
    # With each clip's number, decides everything a clip draws.
    seed: int
    # How many Test clips the Scenario holds.
    clips: int
    # Each clip's length, in seconds.
    clip_seconds: float
    # The Source meetings its people are drawn from, by AMI's name, such as "IS1001b".
    source_meetings: tuple[str, ...]
    # How many people sit at the table, and how many Phones lie on it (ADR 63).
    people: tuple[int, int]
    phones: tuple[int, int]
    # The share of speaking time with two or more people talking at once that turn-taking is pushed toward (ADR 64).
    overlap_share: Span
    # The longest turn dealt, in seconds, so a Scenario can keep its turns quick.
    longest_turn_seconds: float
    # The chance that a turn of 3 seconds or more has someone else's short reply land inside it (ADR 64).
    backchannel_share: float
    # How many of the people say only a line or two, one or two short turns each, all of it inside the clip.
    few_lines_people: tuple[int, int]
    # The room's length, width and height, in metres, and how long its echo takes to die away by 60 dB, in seconds,
    # as the image method is asked for it.
    room_metres: tuple[Span, Span, Span]
    reverberation_seconds: Span
    # How many people sit back from the table, and how far each one's head is from the nearest Phone, in metres.
    far_people: tuple[int, int]
    far_from_phones_metres: Span
    # How loud each person talks, in dB around the table's usual level, so some are quieter than others; and how many
    # people talk more quietly still, and by how many dB more.
    talker_level_db: Span
    quiet_talkers: tuple[int, int]
    quiet_talker_db: Span
    # How loud the room's one faint hum is at its spot, in dB against the table's usual talking level (ADR 64).
    room_noise_db: Span
    # How many other tables chatter in the room, each from its own spot, and how loud each table's talk is there, in dB
    # against the table's usual talking level. Their words are in no Answer key (ADR 64).
    other_tables: tuple[int, int]
    other_table_db: Span
    # How often, in times a minute, each other table's cutlery clinks or someone there laughs, and the room's door
    # opens and shuts; and how loud each such sound is at its spot, in dB against the table's usual talking level.
    clatter_per_minute: Span
    door_per_minute: Span
    clatter_db: Span
    # Each Phone's own mic sensitivity, in dB, and its own hiss, in dB below full scale (ADR 65).
    phone_sensitivity_db: Span
    phone_hiss_dbfs: Span
    # Each Phone but the first gets a made-up clock: its offset, in seconds, and drift, in parts per million (ADR 22),
    # the ranges the earlier build's set used (docs/research/test-clips-and-ami-transcripts.md).
    phone_offset_seconds: Span
    phone_drift_ppm: Span
    # How long each timing check a simulated Phone answers takes there and back, in seconds, drawn afresh for each
    # check; the Phone answers at a moment drawn from within it, so the Clock match meets the scatter it meets live
    # (spec #58).
    timing_check_round_trip_seconds: Span
    # The chance a clip has Phones tapping in late, how many, and when, as a share of the clip's length.
    late_phones_share: float
    late_phones: tuple[int, int]
    late_by_clip_share: Span
    # The chance a clip has one Phone with a stretch of Missing audio, and how long that stretch is, in seconds.
    gap_share: float
    gap_seconds: Span


@dataclass(frozen=True)
class Word:
    """One word said, by a human transcriber's timing: `start_s` to `end_s`, in seconds of its own meeting or clip."""

    text: str
    start_s: float
    end_s: float


@dataclass(frozen=True)
class Turn:
    """One stretch of one person's speech, cut where the meeting's human transcript cuts it, in seconds of the meeting.
    Every word in it is timed and lies within it."""

    start_s: float
    end_s: float
    words: tuple[Word, ...]

    @property
    def seconds(self) -> float:
        """How long the turn lasts, in seconds."""
        return self.end_s - self.start_s


@dataclass(frozen=True)
class SourcePerson:
    """One person as heard by their own headset in one Source meeting (ADR 64).

    `person` names them across meetings, so one person is never seated twice at a table. `laughs` are the stretches,
    in seconds of the meeting, where they laugh without words. `speech(from_s, to_s)` is their headset's audio between
    two moments of the meeting, at SOURCE_RATE, as floats between -1 and 1.
    """

    person: str
    meeting: str
    turns: tuple[Turn, ...]
    laughs: tuple[Span, ...]
    speech: Callable[[float, float], np.ndarray]


@dataclass(frozen=True)
class AnswerLine:
    """One turn of a Test clip's Answer key: who said it and their words, in seconds of the clip (ADR 22)."""

    speaker: str
    start_s: float
    end_s: float
    words: tuple[Word, ...]
