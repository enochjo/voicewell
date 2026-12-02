"""What a Test clip set is made from and holds: Scenarios' recipes, each composed Test clip's Phones, and Answer keys."""

from dataclasses import dataclass
from typing import Any

import numpy as np

# The rate every simulated Phone sends, in samples a second (ADR 120).
PHONE_RATE = 48_000

type Span = tuple[float, float]


@dataclass(frozen=True)
class Recipe:
    """Everything that decides one Scenario's Test clips but the composing code itself (ADR 140). Each `(low, high)` is
    the range a clip draws its own value from. Every value here is an unmeasured starting point (spec #58, ADR 101)."""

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
    # How many people sit at the table, and how many Phones lie on it (ADR 140).
    people: tuple[int, int]
    phones: tuple[int, int]
    # The share of speaking time with two or more people talking at once that turn-taking is pushed toward (ADR 140).
    overlap_share: Span
    # The longest turn dealt, in seconds, so a Scenario can keep its turns quick.
    longest_turn_seconds: float
    # The chance that a turn of 3 seconds or more has someone else's short reply land inside it (ADR 140).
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
    # How loud the room's one faint hum is at its spot, in dB against the table's usual talking level (ADR 140).
    room_noise_db: Span
    # How many other tables chatter in the room, each from its own spot, and how loud each table's talk is there, in dB
    # against the table's usual talking level. Their words are in no Answer key (ADR 140).
    other_tables: tuple[int, int]
    other_table_db: Span
    # How often, in times a minute, each other table's cutlery clinks or someone there laughs, and the room's door
    # opens and shuts; and how loud each such sound is at its spot, in dB against the table's usual talking level.
    clatter_per_minute: Span
    door_per_minute: Span
    clatter_db: Span
    # Each Phone's own mic sensitivity, in dB, and its own hiss, in dB below full scale (ADR 120).
    phone_sensitivity_db: Span
    phone_hiss_dbfs: Span
    # Each Phone but the first gets a made-up clock: its offset, in seconds, and drift, in parts per million (ADR 140),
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
class AnswerLine:
    """One turn of a Test clip's Answer key: who said it and their words, in seconds of the clip (ADR 140)."""

    speaker: str
    start_s: float
    end_s: float
    words: tuple[Word, ...]


@dataclass(frozen=True)
class ComposedPhone:
    """One simulated Phone's audio as it sends it, at PHONE_RATE, and its made-up clock.

    Its own clock reads `offset_s + t * (1 + drift_ppm / 1e6)` at clip time `t`. It taps to record at clip time
    `joins_at_s`, which its clock reads as `taps_at_s`, and each sample follows at PHONE_RATE on that clock.
    `missing` lists the stretches it never sends, in seconds of its own audio; they hold silence.
    """

    audio: np.ndarray
    taps_at_s: float
    joins_at_s: float
    offset_s: float
    drift_ppm: float
    missing: tuple[Span, ...]


@dataclass(frozen=True)
class ComposedClip:
    """One composed Test clip: each Phone in order, the first being the reference, and the Answer key in clip time,
    which is the reference Phone's own time (ADR 140)."""

    phones: list[ComposedPhone]
    answer_key: list[AnswerLine]
    # Where everything was, for anyone listening to or checking the clip: the room, the seats, the Phones and turns.
    layout: dict[str, Any]
