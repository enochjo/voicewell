"""The Listener's port: the one way Hearing asks the models what they heard, every placed Phone's Grid run at a beat
together, each listened to and transcribed, and how each turn sounds. The GPU listener, a fake that hears a script,
and a Replay of Stored model outputs answer it."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple, Protocol

import torch

__all__ = ["RATE", "DiarizerChances", "Guesses", "Heard", "Listener", "SpeakerTurn", "Voiceprint", "Window"]

# The models' rate, in samples a second, that every Phone's audio is converted to.
RATE = 16_000
# The most guesses the speech model's Guesses hold over one stretch, and so the most Stored model outputs keep.
GUESSES = 16


@dataclass(frozen=True)
class Window:
    """One Phone's Grid run at a beat: the window of its audio ending at the beat, and what of it the Diarizer is owed."""

    # The Phone's name, as its Recording gives it, a name of its own in the session.
    phone: str
    # The window's audio at RATE, at most the Hearing grid's window long; shorter only in the Phone's first window.
    samples: torch.Tensor
    # Where the window's first sample falls on the session's clock, in seconds from the session's start.
    starts_at: float
    # How many of the window's last samples the Diarizer hasn't yet heard: all the Phone's audio since its last beat.
    diarizer_owed: int
    # The beat of the Hearing grid the window ends at, counted from the session's start, and where that beat fell in
    # the Phone's audio: the number of the sample after the window's last, counting its audio at RATE from its first.
    beat: int
    place: int


class Guess(NamedTuple):
    """One of the speech model's guesses at what was said over a stretch: some letters, a word break " ", or "" for
    nothing new, with the model's log score for it, higher for likelier. A log score, never a plain chance, so a decoder
    that weighs guesses by word statistics can take it as it is."""

    # A named pair rather than a class of its own: Stored model outputs hold millions, and reading one back as pairs
    # is about a third quicker and smaller.
    spelling: str
    score: float


@dataclass(frozen=True)
class Guesses:
    """The speech model's guesses at what was said over one short stretch of a Grid run's window, `start` to `end` in
    session seconds: up to GUESSES, likeliest first, each spelling once. With one guess picked per stretch, a word is
    the letters between word breaks, and the same letters picked in a row count once unless "" comes between them. A
    Grid run's stretches follow on without gaps or overlaps."""

    start: float
    end: float
    likeliest: tuple[Guess, ...]


@dataclass(frozen=True)
class Voiceprint:
    """How one person's voice sounded over a stretch of speech, as numbers that compare with any other voiceprint from
    the same Listener, whichever Phone heard either: the more alike two voices, the more nearly their numbers
    point the same way."""

    values: tuple[float, ...]


@dataclass(frozen=True)
class SpeakerTurn:
    """A stretch of the session's clock, in seconds from the session's start, in which the Diarizer heard one of a
    Phone's speakers talking, and the voiceprint of their voice over it. Its speakers belong to that Phone's audio
    only, and tell only where one turn ends and the next starts; its voiceprint compares with any Phone's."""

    speaker: int
    start: float
    end: float
    voiceprint: Voiceprint


@dataclass(frozen=True)
class DiarizerChances:
    """The Diarizer's raw chances over one of its streaming steps of a Phone's audio, from `start` to `end` on the
    session's clock, in seconds from the session's start: for each of its frames in turn, which spread evenly over the
    stretch, the chance of each of the Phone's speakers talking, two or more at once included."""

    start: float
    end: float
    frames: tuple[tuple[float, ...], ...]


@dataclass(frozen=True)
class Heard:
    """What the Listener heard of one Phone at a beat: the speech model's guesses over each stretch of its Grid run's
    window, in order; every turn the Diarizer heard in the audio it was owed, each with its voiceprint; and the
    Diarizer's raw chances those turns came from, a step at a time, in order."""

    phone: str
    guesses: tuple[Guesses, ...]
    turns: tuple[SpeakerTurn, ...]
    chances: tuple[DiarizerChances, ...]


@dataclass(frozen=True)
class Spent:
    """How the machine that heard one Shared trip spent it, in seconds unless said otherwise: the whole `trip`; CPU time
    `preparing` the windows and `reading_out` what was heard, GPU waits included; `gpu` time, `transcribing` being the
    speech model's share; the CPU `cores_offered` the program; and `cpu_busy` and `gpu_busy`, the share of time each
    was busy since the trip before or the session's start."""

    trip: float
    preparing: float
    gpu: float
    transcribing: float
    reading_out: float
    cores_offered: int
    cpu_busy: float
    gpu_busy: float


@dataclass(frozen=True)
class Trip:
    """One Shared trip: what was heard in each of its windows, in the order asked, and how the machine that heard it
    spent the trip. A Replay, heard on no machine of its own, spent nothing worth recording, and `spent` is
    None."""

    heard: list[Heard]
    spent: Spent | None


class Listener(Protocol):
    """The models that hear every Phone: one speech model, one Diarizer and one voiceprint model."""

    # Each model's build in words, the speech model's, the Diarizer's, then the voiceprint model's; the same models
    # always give the same builds.
    builds: tuple[str, ...]

    async def hear(self, windows: Sequence[Window]) -> Trip:
        """What was heard in each of `windows`, in order: one Shared trip. Trips come one at a time and each Phone's
        windows beat after beat; a window is heard as it is, whichever trip carries it."""
        ...
