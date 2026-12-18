"""The Trace's port: the key moments inside a session, each said where it happens by the module that decides it,
to the one Recorder the session is handed, as it is handed its clock. A Benchmark run hands in one that keeps them, for
the Viewer; a real session's startup hands in KEEPS_NOTHING."""

from dataclasses import dataclass, field
from typing import Literal, Protocol

__all__ = [
    "KEEPS_NOTHING",
    "BubbleLanguage",
    "DriftFlag",
    "LocalSpeakerAsked",
    "TurnGivenToVoice",
    "Recorder",
    "Saying",
    "TraceEntry",
]

# The lanes the Viewer draws a session's moments in, but Sent to Phone, which it draws from what each Phone received.
type Lane = Literal["Hearing", "Who said it", "Lines", "Translation"]


@dataclass(frozen=True)
class TurnGivenToVoice:
    """A turn given to a voice: from `start` to `end` seconds on the session's clock, to `voice` as Phones call it
    then, such as "Voice 2", or None for a new voice."""

    start: float
    end: float
    voice: str | None


@dataclass(frozen=True)
class DriftFlag:
    """A Local speaker's recent speech, from `start` to `end` seconds on the session's clock, sounding more like
    `sounds_like`, a Voice as Phones call it then, such as "Voice 2", or like no known Voice if None, than its own
    pooled voice. Only watched: nothing is split and no Voice changes."""

    start: float
    end: float
    sounds_like: str | None


@dataclass(frozen=True)
class LocalSpeakerAsked:
    """A Local speaker at a beat, as Who said it hears it: its Phone, by name, and its Diarizer speaker there; its
    latest Turn, from `start` to `end` seconds on the session's clock; and all its speech so far pooled, each Turn's
    voiceprint scaled to a length of 1 times its seconds, summed, `summed`, holding `seconds` of speech."""

    phone: str
    speaker: int
    start: float
    end: float
    summed: tuple[float, ...]
    seconds: float


@dataclass(frozen=True)
class BubbleLanguage:
    """A Bubble's language as newly told or kept: the Bubble, by its first Live line's id; its speech then, from `start`
    to `end` seconds on the session's clock; and its language's code, or None for one no Phone speaks."""

    line: int
    start: float
    end: float
    language: str | None


@dataclass(frozen=True)
class Saying:
    """What a module says of a key moment as it happens: in `lane`; of the Phone named `phone`, or None for the whole
    session; `label` a few words, `explanation` what happened and why, plainly, with any score that decided it beside
    its line; the Live line words heard fed, `live_line`; a turn given to a voice, `given`; a Bubble's language told,
    `bubble_language`; and a Local speaker's drift flagged, `drift`; each else None."""

    lane: Lane
    phone: str | None
    label: str
    explanation: str
    live_line: int | None = None
    given: TurnGivenToVoice | None = None
    bubble_language: BubbleLanguage | None = None
    drift: DriftFlag | None = None


@dataclass(frozen=True)
class TraceEntry(Saying):
    """A key moment, as it was said, `at` seconds on the session's clock, as a Phone's Received times are."""

    at: float = field(kw_only=True)


class Recorder(Protocol):
    """Hears each key moment as it happens, and times it on the session's clock itself, and every beat's Local speakers
    as Who said it hears them, in order. A module asks `keeps` before any work done only to say a moment or a beat's
    Local speakers,
    so a Recorder that keeps nothing costs a session nothing."""

    @property
    def keeps(self) -> bool: ...

    def said(self, saying: Saying) -> None: ...

    def asked(self, local_speakers: tuple[LocalSpeakerAsked, ...]) -> None: ...


class _KeepsNothing:
    keeps = False

    def said(self, saying: Saying) -> None:
        pass

    def asked(self, local_speakers: tuple[LocalSpeakerAsked, ...]) -> None:
        pass


# The Recorder a real session is handed: it keeps nothing, so the Trace never slows or changes the product.
KEEPS_NOTHING: Recorder = _KeepsNothing()
