"""What the Transcript tells whoever watches, beside each change it gives out: why it was made. Every time is in seconds on
the session's clock; a Local speaker is its Phone, by name, and its Diarizer speaker there, `speaker`."""

from dataclasses import dataclass
from typing import Literal

from voicewell.session.transcript.changes import Line, Word
from voicewell.session.transcript.word_scorer import HeardWord


@dataclass(frozen=True)
class VoiceThen:
    """What a voice was called at that moment, which can't be worked out later: its `number`, None before a word is kept for it,
    so while no Phone shows it; its place in the order voices were `made`, from 1; and its Voice name, or None."""

    number: int | None
    made: int
    name: str | None


@dataclass(frozen=True)
class TurnFound:
    """The Diarizer marked a turn of a Local speaker, which has ended."""

    phone: str
    speaker: int
    start: float
    end: float


@dataclass(frozen=True)
class LocalSpeakerAsked:
    """A Local speaker as the Voice decision hears it: its latest turn, from `start` to `end`; and all its speech pooled, each
    turn's voiceprint scaled to a length of 1 times its seconds, summed, `summed`, holding `seconds` of speech."""

    phone: str
    speaker: int
    start: float
    end: float
    summed: tuple[float, ...]
    seconds: float


@dataclass(frozen=True)
class SpeakersAsked:
    """The Voice decision is about to be asked, once a beat, with every Local speaker heard so far."""

    local_speakers: tuple[LocalSpeakerAsked, ...]


@dataclass(frozen=True)
class SpeakerDecided:
    """The Voice decision, with `chance`, put a Local speaker of whom `seconds` were heard in `voice`, one made for it if
    `is_new`. It was in none if `was` is None, or else its speech grew, and its earlier lines move with it."""

    phone: str
    speaker: int
    seconds: float
    was: VoiceThen | None
    voice: VoiceThen
    is_new: bool
    chance: float


@dataclass(frozen=True)
class LeftBy:
    """The Local speaker a voice was left empty by."""

    phone: str
    speaker: int


@dataclass(frozen=True)
class VoicesMerged:
    """The voice `merged` became part of `into`, as `left_by`, the last Local speaker in it, was put in the other, or, with None,
    as a person gave both one name."""

    merged: VoiceThen
    into: VoiceThen
    left_by: LeftBy | None


@dataclass(frozen=True)
class TurnGiven:
    """A Local speaker's turn so far was given to its `voice`; given again once the Local speaker moves."""

    phone: str
    speaker: int
    start: float
    end: float
    voice: VoiceThen


@dataclass(frozen=True)
class SpeakerDrifted:
    """A Local speaker's speech from `start` to `end` sounds more like the voice `sounds_like`, with `chance`, or like no known
    one if None, than like its own speech before it, with the chance `its_own`. Only told: nothing is split or moved."""

    phone: str
    speaker: int
    start: float
    end: float
    sounds_like: VoiceThen | None
    chance: float
    its_own: float


@dataclass(frozen=True)
class CandidateWeighed:
    """One answer to what was said at a spot: a `word`, or None for nothing; and the chance the word scorer gave it."""

    word: str | None
    chance: float


@dataclass(frozen=True)
class SpotWeighed:
    """The word scorer made a spot final, from `start` to `end`: its candidates, likeliest first, the first being shown, their
    chances adding up to 1. `phone` heard what is shown, or for nothing, was surest of what it heard."""

    phone: str
    start: float
    end: float
    candidates: tuple[CandidateWeighed, ...]


@dataclass(frozen=True)
class WordGiven:
    """The word picked at a spot, `word`, went to a Local speaker of its Phone, and so to its voice: the one the Diarizer gave
    the highest mean `chance` over it, or, with None, the one last heard, as it gave nobody any."""

    word: HeardWord
    speaker: int
    chance: float | None


@dataclass(frozen=True)
class WordDropped:
    """A spot from `start` to `end`, whose surest word was `word`, was dropped unshown, as it came after its voice's words from
    `final_from` to `final_to`, heard on the Phone `final_on`, were final."""

    word: HeardWord
    start: float
    end: float
    final_from: float
    final_to: float
    final_on: str


@dataclass(frozen=True)
class WordsTaken:
    """Every word heard in the spots made final at one beat."""

    words: tuple[HeardWord, ...]


@dataclass(frozen=True)
class LineHeard:
    """At one beat the line `line` was heard: words of it made `final` there, and all its `provisional` ones, each with the Phone
    it is from. It then read `text`."""

    line: int
    final: tuple[Word, ...]
    provisional: tuple[Word, ...]
    text: tuple[str, ...]


@dataclass(frozen=True)
class Paused:
    """A line ended as its person paused, for `seconds` so far or before their next word, at least the Config's `least`."""

    seconds: float
    least: float


@dataclass(frozen=True)
class TooLong:
    """A line ended as its next word would have made it `seconds` long, past the Config's `longest`."""

    seconds: float
    longest: float


@dataclass(frozen=True)
class CutShort:
    """A line ended for another reason."""

    by: Literal[
        "another voice on its Phone",
        "a word picked later but said before its last",
        "its voice merging into another that was talking",
        "its Local speaker moving",
        "its Recording ending",
    ]


type Cut = Paused | TooLong | CutShort


@dataclass(frozen=True)
class LineSaved:
    """`line` was saved, as `why` says."""

    line: Line
    why: Cut


type TranscriptEvent = (
    TurnFound
    | SpeakersAsked
    | SpeakerDecided
    | VoicesMerged
    | TurnGiven
    | SpeakerDrifted
    | SpotWeighed
    | WordGiven
    | WordDropped
    | WordsTaken
    | LineHeard
    | LineSaved
)
