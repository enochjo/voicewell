from array import array
from dataclasses import dataclass
from typing import Literal

from voicewell.session.ids import AudioKey, TurnId, VoiceNumber
from voicewell.shared.desk_link import PageKey
from voicewell.shared.languages import READABLE
from voicewell.shared.wire import Unreadable, read_exactly

TEXT_PATH = "/phone"
AUDIO_PATH = "/phone/audio"

_RATES = range(8_000, 96_001)


@dataclass(frozen=True)
class Arrived:
    key: PageKey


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


def read_arrival(text: str) -> Arrived | Unreadable:
    return read_exactly(text, Arrived)


def read_from_phone(text: str) -> FromPhoneLetIn | Unreadable:
    said = read_exactly(text, FromPhoneLetIn)
    if isinstance(said, LanguageChosen) and said.language not in READABLE:
        return Unreadable(f"no Phone reads {said.language}")
    return said


@dataclass(frozen=True)
class LetIn:
    audio_key: AudioKey


type Progress = Literal["on_its_way", "written", "not_captioned"]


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
    audio_key: AudioKey
    rate: int
    at: float


def read_tap(text: str) -> TappedToRecord | Unreadable:
    tapped = read_exactly(text, TappedToRecord)
    if isinstance(tapped, TappedToRecord) and tapped.rate not in _RATES:
        return Unreadable(f"no Phone records at {tapped.rate}")
    return tapped


def sound_sent(samples: array[int]) -> bytes:
    return samples.tobytes()


def sound_heard(sent: bytes) -> array[int]:
    return array("h", sent)
