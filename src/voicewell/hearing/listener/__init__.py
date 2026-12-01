"""The Listener's port (ADR 39): the one way Hearing asks the models what they heard, every placed Phone's Grid runs
at a beat together, each listened to and only the chosen ones transcribed (ADR 78), and how each of every Phone's turns
sounds (ADR 77). Its adapter, the GPU listener, its fake, which hears a script, and its Replay, which answers from a
Recorded hearing, sit beside it."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple, Protocol

import math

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
    # Whether the speech model hears the window too; the Diarizer and the voiceprint model always do (ADR 78).
    transcribed: bool


class Guess(NamedTuple):
    """One of the speech model's guesses at what was said over a stretch: some letters, a word break " ", or "" for
    nothing new, with the model's log score for it, higher for likelier. A log score, never a plain chance, so a decoder
    that weighs guesses by word statistics can take it as it is (issue #94)."""

    # A named pair rather than a class of its own: a Recorded hearing holds millions, and reading one back as pairs
    # is about a third quicker and smaller (#105).
    spelling: str
    score: float


@dataclass(frozen=True)
class Guesses:
    """The speech model's guesses at what was said over one short stretch of a Grid run's window, from `start` to `end`
    on the session's clock, in seconds from the session's start: up to 16, likeliest first, each spelling once. They come
    from its 16 likeliest tokens, and tokens spelt the same are written once, with the likeliest one's score (ADR 12).

    Once one guess is picked from each stretch, a word is the letters picked between word breaks, and the same letters
    picked in stretches one after another are written once, unless "" is picked between them. A Grid run's stretches
    follow on without gaps or overlaps.
    """

    start: float
    end: float
    likeliest: tuple[Guess, ...]


@dataclass(frozen=True)
class Voiceprint:
    """How one person's voice sounded over a stretch of speech, as numbers that compare with any other voiceprint from
    the same Listener, whichever Phone heard either (#225)."""

    values: tuple[float, ...]

    def likeness(self, other: "Voiceprint") -> float:
        """How alike the two voices sound, from -1 to 1: 1 for voiceprints pointing the same way, higher the likelier
        both are one person's (docs/research/voiceprint-models-on-test-clips.md)."""
        dot = sum(a * b for a, b in zip(self.values, other.values, strict=True))
        return dot / math.sqrt(sum(a * a for a in self.values) * sum(b * b for b in other.values))

    def pooled_with(self, other: "Voiceprint") -> "Voiceprint":
        """One voiceprint of the speech pooled into this one and `other`'s, `other` counting as much as each voiceprint
        already pooled into this one, however loud. A voiceprint of all 0s has none pooled into it."""
        length = math.sqrt(sum(value * value for value in other.values))
        return Voiceprint(tuple(mine + value / length for mine, value in zip(self.values, other.values, strict=True)))


@dataclass(frozen=True)
class SpeakerTurn:
    """A stretch of the session's clock, in seconds from the session's start, in which the Diarizer heard one of a
    Phone's speakers talking, and the voiceprint of their voice over it. Its speakers belong to that Phone's audio
    only, and tell only where one turn ends and the next starts (ADR 77); its voiceprint compares with any Phone's."""

    speaker: int
    start: float
    end: float
    voiceprint: Voiceprint


@dataclass(frozen=True)
class Heard:
    """What the Listener heard of one Phone at a beat: the speech model's guesses over each stretch of its Grid run's
    window, in order, none when the window wasn't transcribed, and every turn the Diarizer heard in the audio it was
    owed, each with its voiceprint."""

    phone: int
    guesses: tuple[Guesses, ...]
    turns: tuple[SpeakerTurn, ...]


@dataclass(frozen=True)
class Spent:
    """How the machine that heard one Shared trip spent it, for the trip's App log entry (ADR 36), each in seconds
    unless said otherwise: `trip`, how long the trip took there; `preparing` and `reading_out`, how long its CPU spent
    readying the windows for its GPU and turning what the GPU gave into what was heard, the latter including any wait
    for the GPU to finish; `gpu`, how long the GPU worked on the trip; `cores_offered`, how many CPU cores the machine
    offers the program; and `cpu_busy` and `gpu_busy`, each a share, how busy the CPU's cores offered and the GPU
    were from the end of the trip before, or the session's start, to the end of this one."""

    trip: float
    preparing: float
    gpu: float
    reading_out: float
    cores_offered: int
    cpu_busy: float
    gpu_busy: float


@dataclass(frozen=True)
class Trip:
    """One Shared trip: what was heard in each of its windows, in the order asked, and how the machine that heard it
    spent the trip (ADR 36). A Replay, heard on no machine of its own, spent nothing worth recording, and `spent` is
    None."""

    heard: list[Heard]
    spent: Spent | None


class Listener(Protocol):
    """The models that hear every Phone: one speech model, one Diarizer and one voiceprint model."""

    # Each model's build in words, the speech model's, the Diarizer's, then the voiceprint model's; the same models
    # always give the same builds.
    builds: tuple[str, ...]

    async def hear(self, windows: Sequence[Window]) -> Trip:
        """What was heard in each of `windows`, in the same order: one Shared trip, carrying every placed Phone's Grid
        run at each beat ready to be heard, usually one beat, more when a Phone or the Listener catches up. Every
        window is listened to by the Diarizer and the voiceprint model, and only those `transcribed` by the speech
        model (ADR 78). Each Phone's windows arrive beat after beat, within a trip and from one trip to the next, so
        its Diarizer's memory of its speakers carries on from its last window. A Phone's first windows may be shorter than the rest and
        share a trip with full ones; each window is heard as it is, never padded, so what is heard in it doesn't
        depend on which trip carried it (ADR 36)."""
        ...
