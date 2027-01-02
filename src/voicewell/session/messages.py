from array import array
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import groupby
from typing import Literal

from voicewell.session.ids import AudioKey, TurnId, VoiceNumber
from voicewell.shared.desk_link import SessionKey
from voicewell.shared.languages import LanguageCode
from voicewell.shared.wire import read_exactly

TEXT_PATH = "/phone"
AUDIO_PATH = "/phone/audio"

_RATES = range(8_000, 96_001)


@dataclass(frozen=True)
class Arrived:
    key: SessionKey


@dataclass(frozen=True)
class LanguageChosen:
    language: LanguageCode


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
    return read_exactly(text, FromPhoneLetIn)


@dataclass(frozen=True)
class LetIn:
    audio_key: AudioKey


type Progress = Literal["on_its_way", "written", "not_captioned"]


@dataclass(frozen=True)
class Part:
    says: str
    in_doubt: bool


type Words = tuple[Part, ...]


@dataclass(frozen=True)
class Bubble:
    id: TurnId
    caption: Words
    heard: Words | None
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


@dataclass(frozen=True)
class NotTranslated:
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
    | NotTranslated
    | HostsCredits
    | SessionEnded
)


@dataclass(frozen=True)
class TappedToRecord:
    audio_key: AudioKey
    rate: int
    at: float


def read_tap(text: str) -> TappedToRecord | None:
    tapped = read_exactly(text, TappedToRecord)
    return tapped if tapped is not None and tapped.rate in _RATES else None


def sound_sent(samples: array[int]) -> bytes:
    return samples.tobytes()


def sound_heard(sent: bytes) -> array[int]:
    return array("h", sent)


def sure(words: str) -> Words:
    return (Part(words, in_doubt=False),) if words else ()


def plain(words: Words) -> str:
    return "".join(part.says for part in words)


def joined(*each: Words) -> Words:
    spaced = [part for words in each if words for part in (Part(" ", in_doubt=False), *words)][1:]
    return marked(plain(tuple(spaced)), (part.in_doubt for part in spaced for _ in part.says))


def within(words: Words, places: range) -> Words:
    in_doubt = [part.in_doubt for part in words for _ in part.says]
    return marked(plain(words)[places.start : places.stop], in_doubt[places.start : places.stop])


def marked(words: str, in_doubt: Iterable[bool]) -> Words:
    return tuple(
        Part("".join(letter for letter, _ in alike), is_doubted)
        for is_doubted, alike in groupby(zip(words, in_doubt, strict=True), key=lambda each: each[1])
    )
