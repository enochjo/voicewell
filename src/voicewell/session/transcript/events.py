from dataclasses import dataclass
from typing import Literal

from voicewell.session.transcript.changes import Line, Word
from voicewell.session.transcript.word_scorer import HeardWord


@dataclass(frozen=True)
class VoiceThen:
    number: int | None
    made: int
    name: str | None


@dataclass(frozen=True)
class TurnFound:
    phone: str
    speaker: int
    start: float
    end: float


@dataclass(frozen=True)
class LocalSpeakerAsked:
    phone: str
    speaker: int
    start: float
    end: float
    summed: tuple[float, ...]
    seconds: float


@dataclass(frozen=True)
class SpeakersAsked:
    local_speakers: tuple[LocalSpeakerAsked, ...]


@dataclass(frozen=True)
class SpeakerDecided:
    phone: str
    speaker: int
    seconds: float
    was: VoiceThen | None
    voice: VoiceThen
    is_new: bool
    chance: float


@dataclass(frozen=True)
class LeftBy:
    phone: str
    speaker: int


@dataclass(frozen=True)
class VoicesMerged:
    merged: VoiceThen
    into: VoiceThen
    left_by: LeftBy | None


@dataclass(frozen=True)
class TurnGiven:
    phone: str
    speaker: int
    start: float
    end: float
    voice: VoiceThen


@dataclass(frozen=True)
class SpeakerDrifted:
    phone: str
    speaker: int
    start: float
    end: float
    sounds_like: VoiceThen | None
    chance: float
    its_own: float


@dataclass(frozen=True)
class CandidateWeighed:
    word: str | None
    chance: float


@dataclass(frozen=True)
class SpotWeighed:
    phone: str
    start: float
    end: float
    candidates: tuple[CandidateWeighed, ...]


@dataclass(frozen=True)
class WordGiven:
    word: HeardWord
    speaker: int
    chance: float | None


@dataclass(frozen=True)
class WordDropped:
    word: HeardWord
    start: float
    end: float
    final_from: float
    final_to: float
    final_on: str


@dataclass(frozen=True)
class WordsTaken:
    words: tuple[HeardWord, ...]


@dataclass(frozen=True)
class LineHeard:
    line: int
    final: tuple[Word, ...]
    provisional: tuple[Word, ...]
    text: tuple[str, ...]


@dataclass(frozen=True)
class Paused:
    seconds: float
    least: float


@dataclass(frozen=True)
class TooLong:
    seconds: float
    longest: float


@dataclass(frozen=True)
class CutShort:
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
