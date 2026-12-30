from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path

import numpy as np
import numpy.typing as npt
import soundfile

from voicewell.session.ids import VoiceNumber
from voicewell.shared.keys import Key
from voicewell.shared.languages import Language
from voicewell.shared.wire import read_any_version, written

__all__ = [
    "RATE",
    "ROOMS",
    "Caption",
    "Grade",
    "HaikuSettings",
    "Line",
    "MicOff",
    "Played",
    "Read",
    "Reading",
    "Room",
    "RoomPhone",
    "ShownIn",
    "Spoken",
    "Stopped",
    "StoredRoom",
]

ROOMS = Path("benchmark-data/rooms")
RATE = 24_000


class Stopped(Exception):
    pass


class Grade(IntEnum):
    NEITHER = 0
    GIST = 1
    EVERY_FACT = 2


@dataclass(frozen=True)
class HaikuSettings:
    haiku_api_key: Key


@dataclass(frozen=True)
class Spoken:
    person: str
    language: Language
    text: str
    start: float
    end: float


@dataclass(frozen=True)
class MicOff:
    start: float
    end: float


@dataclass(frozen=True)
class RoomPhone:
    delay_seconds: float
    jitter_seconds: float
    mic_off: tuple[MicOff, ...]


@dataclass(frozen=True)
class Room:
    phones: tuple[RoomPhone, ...]
    spoken: tuple[Spoken, ...]


@dataclass(frozen=True)
class Caption:
    voice: VoiceNumber
    text: str
    start: float
    end: float
    shown_at: float


@dataclass(frozen=True)
class ShownIn:
    language: Language
    captions: tuple[Caption, ...]


@dataclass(frozen=True)
class Played:
    room: str
    spoken: tuple[Spoken, ...]
    shown: tuple[ShownIn, ...]


@dataclass(frozen=True)
class Line:
    caption: Caption
    credited_to: str | None
    understood: str


@dataclass(frozen=True)
class Reading:
    read_in: Language
    spoken: Spoken
    lines: tuple[Line, ...]
    strays: tuple[Caption, ...]
    right_person: bool
    grade: int
    why: str


@dataclass(frozen=True)
class Read:
    room: str
    readings: tuple[Reading, ...]


@dataclass(frozen=True)
class Recorded:
    room: Room
    sound: npt.NDArray[np.int16]


class StoredRoom:
    def __init__(self, path: Path) -> None:
        self.name = path.stem
        self.recording = (path.with_suffix(".flac"), path.with_suffix(".json"))
        self.played_file = path.with_suffix(".played")
        self._read_file = path.with_suffix(".read")

    def keep(self, room: Room, sound: npt.NDArray[np.float64]) -> None:
        sound_file, room_file = self.recording
        sound_file.parent.mkdir(parents=True, exist_ok=True)
        soundfile.write(sound_file, sound, RATE, subtype="PCM_16")
        room_file.write_text(written(room))

    def recorded(self) -> Recorded:
        sound_file, room_file = self.recording
        sound, rate = soundfile.read(sound_file, dtype="int16", always_2d=True)
        assert rate == RATE, f"{sound_file} was recorded at another rate"
        return Recorded(read_any_version(room_file.read_text(), Room), sound)

    def keep_played(self, played: Played) -> None:
        self.played_file.write_text(written(played))

    def played(self) -> Played:
        return read_any_version(self.played_file.read_text(), Played)

    def keep_read(self, read: Read) -> None:
        self._read_file.write_text(written(read))
