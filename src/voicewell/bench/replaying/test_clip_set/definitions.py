from dataclasses import dataclass
from typing import Any

import numpy as np

from voicewell.played_table import SimulatedPhone

# Samples a second (ADR 120).
PHONE_RATE = 48_000

type Span = tuple[float, float]


@dataclass(frozen=True)
class Recipe:
    """Everything that decides one Scenario's Test clips but the composing code (ADR 140). Each `(low, high)` is the range
    a clip draws its own value from. Every value is an unmeasured starting point (spec #58, ADR 103)."""

    scenario: str
    # With each clip's number, decides everything a clip draws.
    seed: int
    clips: int
    clip_seconds: float
    # By AMI's name, such as "IS1001b".
    source_meetings: tuple[str, ...]
    people: tuple[int, int]
    phones: tuple[int, int]
    # What turn-taking is pushed toward, not a guarantee.
    overlap_share: Span
    longest_turn_seconds: float
    # The chance a turn of 3 seconds or more has someone else's short reply land inside it.
    backchannel_share: float
    # People who say one or two short turns, all inside the clip.
    few_lines_people: tuple[int, int]
    # Length, width and height; the echo's time to die away by 60 dB, as the image method is asked for it.
    room_metres: tuple[Span, Span, Span]
    reverberation_seconds: Span
    # Head to nearest Phone.
    far_people: tuple[int, int]
    far_from_phones_metres: Span
    # Every dB below is against the table's usual talking level, except the Phones' own.
    talker_level_db: Span
    quiet_talkers: tuple[int, int]
    quiet_talker_db: Span
    room_noise_db: Span
    # Other tables' words are in no Answer key.
    other_tables: tuple[int, int]
    other_table_db: Span
    # Times a minute: each other table's clinks and laughs, and the door.
    clatter_per_minute: Span
    door_per_minute: Span
    clatter_db: Span
    # Hiss in dB below full scale.
    phone_sensitivity_db: Span
    phone_hiss_dbfs: Span
    # Every Phone but the first gets a made-up clock (docs/research/test-clips-and-ami-transcripts.md).
    phone_offset_seconds: Span
    phone_drift_ppm: Span
    # Drawn afresh for each timing check, the Phone answering at a moment within it, as live (spec #58).
    timing_check_round_trip_seconds: Span
    # The chance of late Phones, and when, as a share of the clip's length.
    late_phones_share: float
    late_phones: tuple[int, int]
    late_by_clip_share: Span
    # The chance one Phone has a stretch of Missing audio.
    gap_share: float
    gap_seconds: Span


@dataclass(frozen=True)
class Word:
    """Timed by a human transcriber, in seconds of its own meeting or clip."""

    text: str
    start_s: float
    end_s: float


@dataclass(frozen=True)
class AnswerLine:
    """In seconds of the clip."""

    speaker: str
    start_s: float
    end_s: float
    words: tuple[Word, ...]


@dataclass(frozen=True)
class ComposedPhone:
    """`audio` is everything it records from its tap, at PHONE_RATE on its own clock, its Missing audio as silence."""

    audio: np.ndarray
    plays_as: SimulatedPhone


@dataclass(frozen=True)
class ComposedClip:
    """The first Phone is the reference, and the Answer key is in its time."""

    phones: list[ComposedPhone]
    answer_key: list[AnswerLine]
    # Kept for a person checking the clip: the room, the seats, the Phones and turns.
    layout: dict[str, Any]
