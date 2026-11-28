"""The Listener's port (ADR 39): the one way Hearing asks the models what they heard, every placed Phone's Grid runs
at a beat together (ADR 36). Its adapter, the GPU listener, its fake, which hears a script, and its Replay, which
answers from a Recorded hearing, sit beside it."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import torch

# The models' rate, in samples a second, that every Phone's audio is converted to (ADR 67).
RATE = 16_000


@dataclass(frozen=True)
class Window:
    """One Phone's Grid run at a beat: the window of its audio ending at the beat, and what of it the Diarizer is owed."""

    # The Phone, numbered from 1 in the order Phones tapped to record.
    phone: int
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


@dataclass(frozen=True)
class Guesses:
    """The speech model's guesses at what was said over one short stretch of a Grid run's window, from `start` to `end`
    on the session's clock, in seconds from the session's start: its 16 likeliest, likeliest first (ADR 12).

    A guess is some letters, a word break " ", or "" for nothing new. Once one guess is picked from each stretch, a word
    is the letters picked between word breaks, and the same letters picked in stretches one after another are written
    once, unless "" is picked between them. A Grid run's stretches follow on without gaps or overlaps.
    """

    start: float
    end: float
    likeliest: tuple[str, ...]


@dataclass(frozen=True)
class SpeakerTurn:
    """A stretch of the session's clock, in seconds from the session's start, in which the Diarizer heard one of a
    Phone's speakers talking. Its speakers belong to that Phone's audio only (ADR 18)."""

    speaker: int
    start: float
    end: float


@dataclass(frozen=True)
class Heard:
    """What the Listener heard of one Phone at a beat: the speech model's guesses over each stretch of its Grid run's
    window, in order, and every turn the Diarizer heard in the audio it was owed."""

    phone: int
    guesses: tuple[Guesses, ...]
    turns: tuple[SpeakerTurn, ...]


class Listener(Protocol):
    """The pair of models that hears every Phone: one speech model and one Diarizer."""

    # Each model's build, the speech model's first, in words; the same models always give the same builds.
    builds: tuple[str, ...]

    async def hear(self, windows: Sequence[Window]) -> list[Heard]:
        """What was heard in each of `windows`, in the same order: one Shared trip, carrying every placed Phone's Grid
        run at each beat ready to be heard, usually one beat, more when a Phone or the Listener catches up. Each
        Phone's windows arrive beat after beat, within a trip and from one trip to the next, so its Diarizer's memory
        of its speakers carries on from its last window. A Phone's first windows may be shorter than the rest and
        share a trip with full ones; each window is heard as it is, never padded, so what is heard in it doesn't
        depend on which trip carried it (ADR 36)."""
        ...
