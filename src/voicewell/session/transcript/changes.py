from dataclasses import dataclass

from voicewell.shared.desk_link import EnrolledVoice, VoiceId


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float
    final: float
    phone: str


@dataclass(frozen=True)
class Line:
    id: int
    voice: int | None
    words: tuple[Word, ...]
    partial: tuple[str, ...]
    said_at: float
    ends_at: float
    saved: bool

    @property
    def texts(self) -> tuple[str, ...]:
        return (*(word.text for word in self.words), *self.partial)


@dataclass(frozen=True)
class SpeechMoved:
    was: int
    voice: int
    lines: tuple[int, ...]
    merged: bool


@dataclass(frozen=True)
class VoiceName:
    voice: int
    name: str


@dataclass(frozen=True)
class TranscriptChange:
    names: tuple[VoiceName, ...]
    moved: tuple[SpeechMoved, ...]
    lines: tuple[Line, ...]
    heard_to: float
    final_to: float
    keep: tuple[EnrolledVoice, ...]
    forget: tuple[VoiceId, ...]
