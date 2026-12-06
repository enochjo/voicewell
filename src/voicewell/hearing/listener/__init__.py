"""The Listener's port (ADR 150): the one way Hearing asks the models what they heard, every placed Phone's Grid runs
at a beat together, each listened to and only the chosen ones transcribed (ADR 120), and how each of every Phone's turns
sounds (ADR 121). Its adapter, the GPU listener, its fake, which hears a script, and its Replay, which answers from a
Recorded hearing, sit beside it."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple, Protocol

import torch

# The models' rate, in samples a second, that every Phone's audio is converted to (ADR 120).
RATE = 16_000
# The most guesses the speech model's Guesses hold over one stretch, and so the most a Recorded hearing keeps (ADR 121).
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
    # Whether the speech model hears the window too; the Diarizer and the voiceprint model always do (ADR 120).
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
    on the session's clock, in seconds from the session's start: up to GUESSES, likeliest first, each spelling once. They
    come from its GUESSES likeliest tokens, and tokens spelt the same are written once, with the likeliest one's score (ADR 121).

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
    the same Listener, whichever Phone heard either (#225): the more alike two voices, the more nearly their numbers
    point the same way."""

    values: tuple[float, ...]


@dataclass(frozen=True)
class SpeakerTurn:
    """A stretch of the session's clock, in seconds from the session's start, in which the Diarizer heard one of a
    Phone's speakers talking, and the voiceprint of their voice over it. Its speakers belong to that Phone's audio
    only, and tell only where one turn ends and the next starts (ADR 121); its voiceprint compares with any Phone's."""

    speaker: int
    start: float
    end: float
    voiceprint: Voiceprint


@dataclass(frozen=True)
class DiarizerChances:
    """The Diarizer's raw chances over one of its streaming steps of a Phone's audio, from `start` to `end` on the
    session's clock, in seconds from the session's start: for each of its frames in turn, which spread evenly over the
    stretch, the chance of each of the Phone's speakers talking, two or more at once included (spec #531)."""

    start: float
    end: float
    frames: tuple[tuple[float, ...], ...]


@dataclass(frozen=True)
class Separated:
    """One voice pulled out of a transcribed window where the Diarizer heard two of its Phone's speakers talking at
    once (spec #531): the speech model's guesses over each stretch of the whole window as that voice, in order, and
    `speaker`, the Diarizer speaker the voice is. Of the words heard in the window, those starting from `start` to
    `end`, on the session's clock, are heard from its separated voices in place of its own guesses."""

    speaker: int
    start: float
    end: float
    guesses: tuple[Guesses, ...]


@dataclass(frozen=True)
class Heard:
    """What the Listener heard of one Phone at a beat: the speech model's guesses over each stretch of its Grid run's
    window, in order, none when the window wasn't transcribed, every turn the Diarizer heard in the audio it was
    owed, each with its voiceprint, the Diarizer's raw chances that turns came from, a step at a time, in order, and,
    when the Listener separates voices and the transcribed window held two people at once, the two voices separated."""

    phone: str
    guesses: tuple[Guesses, ...]
    turns: tuple[SpeakerTurn, ...]
    chances: tuple[DiarizerChances, ...] = ()
    separated: tuple[Separated, ...] = ()


@dataclass(frozen=True)
class Spent:
    """How the machine that heard one Shared trip spent it, for the trip's App log entry (ADR 120), each in seconds
    unless said otherwise: `trip`, how long the trip took there; `preparing` and `reading_out`, how long its CPU spent
    readying the windows for its GPU and turning what the GPU gave into what was heard, the latter including any wait
    for the GPU to finish; `gpu`, how long the GPU worked on the trip, and `transcribing`, how much of that was the
    speech model's, the rest being listening's (ADR 120); `cores_offered`, how many CPU cores the machine
    offers the program; and `cpu_busy` and `gpu_busy`, each a share, how busy the CPU's cores offered and the GPU
    were from the end of the trip before, or the session's start, to the end of this one."""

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
    spent the trip (ADR 120). A Replay, heard on no machine of its own, spent nothing worth recording, and `spent` is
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
        model (ADR 120). Trips are asked one after another, the next only once the last is answered, so a Listener
        may wait, or hear off the event loop, during one (ADR 120). Each Phone's windows arrive beat after beat,
        within a trip and from one trip to the next, so its Diarizer's memory of its speakers carries on from its last
        window. A Phone's first windows may be shorter than the rest and
        share a trip with full ones; each window is heard as it is, never padded, so what is heard in it doesn't
        depend on which trip carried it (ADR 120)."""
        ...
