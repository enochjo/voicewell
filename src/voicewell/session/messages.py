from array import array
from dataclasses import dataclass
from typing import Literal

from voicewell.session.ids import TurnId, VoiceNumber
from voicewell.shared.languages import READABLE
from voicewell.shared.wire import read_exactly

TEXT_PATH = "/phone"
AUDIO_PATH = "/phone/audio"

_RATES = range(8_000, 96_001)


@dataclass(frozen=True)
class Arrived:
    key: str


@dataclass(frozen=True)
class LanguageChosen:
    language: str


@dataclass(frozen=True)
class NameVoice:
    bubble: TurnId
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
    match said:
        case LanguageChosen(language) if language not in READABLE:
            return None
        case None | LanguageChosen() | NameVoice() | EndSession():
            return said


@dataclass(frozen=True)
class LetIn:
    audio_key: str


type Progress = Literal["on_its_way", "written", "not_captioned"]


def is_written(progress: Progress) -> bool:
    match progress:
        case "written":
            return True
        case "on_its_way" | "not_captioned":
            return False


@dataclass(frozen=True)
class Bubble:
    id: TurnId
    caption: str
    heard: str | None
    progress: Progress


@dataclass(frozen=True)
class BubbleGone:
    id: TurnId


@dataclass(frozen=True)
class SaidBy:
    voice: VoiceNumber | None
    bubbles: tuple[TurnId, ...]


@dataclass(frozen=True)
class VoiceNamed:
    voice: VoiceNumber
    name: str


@dataclass(frozen=True)
class CaughtUp:
    pass


@dataclass(frozen=True)
class PeopleHere:
    count: int


type LanguageChange = Literal["joined", "left", "changed"]


@dataclass(frozen=True)
class LanguagesChanged:
    change: LanguageChange
    language: str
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
    | SaidBy
    | VoiceNamed
    | CaughtUp
    | PeopleHere
    | LanguagesChanged
    | VoicesNotRead
    | HostsCredits
    | SessionEnded
)


@dataclass(frozen=True)
class TappedToRecord:
    audio_key: str
    rate: int
    at: float


def read_tap(text: str) -> TappedToRecord | None:
    tapped = read_exactly(text, TappedToRecord)
    return tapped if tapped is not None and tapped.rate in _RATES else None


def sound_sent(samples: array[int]) -> bytes:
    return samples.tobytes()


def sound_heard(sent: bytes) -> array[int]:
    return array("h", sent)
