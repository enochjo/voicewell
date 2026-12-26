from array import array
from dataclasses import dataclass
from typing import Literal

from voicewell.shared.languages import READABLE
from voicewell.shared.wire import read_exactly

TEXT_PATH = "/phone"
AUDIO_PATH = "/phone/audio"

NOT_LET_IN = 4003

_RATES = range(8_000, 96_001)


@dataclass(frozen=True)
class Arrived:
    key: str


@dataclass(frozen=True)
class LanguageChosen:
    language: str


@dataclass(frozen=True)
class NameVoice:
    voice: int
    name: str
    remember: bool


@dataclass(frozen=True)
class EndSession:
    pass


type FromPhoneLetIn = LanguageChosen | NameVoice | EndSession
type FromPhone = Arrived | FromPhoneLetIn


def read_arrival(text: str) -> Arrived | None:
    return read_exactly(text, Arrived)


def read_from_phone(text: str) -> FromPhoneLetIn | None:
    said = read_exactly(text, FromPhoneLetIn)
    return None if isinstance(said, LanguageChosen) and said.language not in READABLE else said


@dataclass(frozen=True)
class LetIn:
    audio_key: str


@dataclass(frozen=True)
class Bubble:
    id: int
    voice: int | None
    final: tuple[str, ...]
    partial: tuple[str, ...]
    heard: tuple[str, ...]
    speaking: bool
    not_translated: bool


@dataclass(frozen=True)
class BubbleGone:
    id: int


@dataclass(frozen=True)
class Corrected:
    bubbles: tuple[Bubble, ...]
    gone: tuple[int, ...]


@dataclass(frozen=True)
class VoiceNamed:
    voice: int
    name: str


type SessionChange = Literal["joined", "left", "changed"]


@dataclass(frozen=True)
class SessionLanguages:
    spoken: tuple[str, ...]
    here: int
    change: SessionChange
    language: str | None
    yours: bool


@dataclass(frozen=True)
class VoicesNotRead:
    pass


@dataclass(frozen=True)
class HostsCredits:
    low: bool


@dataclass(frozen=True)
class SessionEnded:
    pass


type ToPhone = (
    LetIn
    | Bubble
    | BubbleGone
    | Corrected
    | VoiceNamed
    | SessionLanguages
    | VoicesNotRead
    | HostsCredits
    | SessionEnded
)


@dataclass(frozen=True)
class TappedToRecord:
    audio_key: str
    rate: int
    at: float
    name: str | None


@dataclass(frozen=True)
class TimingCheckAnswered:
    number: int
    at: float


type FromRecorder = TappedToRecord | TimingCheckAnswered


@dataclass(frozen=True)
class TimingCheck:
    number: int


type ToRecorder = TimingCheck


def read_tap(text: str) -> TappedToRecord | None:
    tapped = read_exactly(text, TappedToRecord)
    return tapped if tapped is not None and tapped.rate in _RATES else None


def read_timing_answer(text: str) -> TimingCheckAnswered | None:
    return read_exactly(text, TimingCheckAnswered)


def sound_sent(samples: array[int]) -> bytes:
    return samples.tobytes()


def sound_heard(sent: bytes) -> array[int]:
    return array("h", sent)
