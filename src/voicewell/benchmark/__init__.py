from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
from typing import Literal

import numpy as np
import numpy.typing as npt
import soundfile

from voicewell.shared.languages import LanguageCode, SpokenLanguage
from voicewell.shared.wire import read_any_version, written

__all__ = [
    "RATE",
    "ROOMS",
    "Ask",
    "AskedFor",
    "Caption",
    "Gauges",
    "Grade",
    "HaikuSettings",
    "Line",
    "MicOff",
    "Played",
    "Read",
    "Reading",
    "Room",
    "RoomPhone",
    "RoomTimed",
    "ShownIn",
    "Spoken",
    "Step",
    "Stopped",
    "StoredRoom",
]

ROOMS = Path("benchmark-data/rooms")
RATE = 24_000

type AskedFor = Literal["who_talks", "live", "settled", "judged"]


class Stopped(Exception):
    pass


class Grade(IntEnum):
    NEITHER = 0
    GIST = 1
    EVERY_FACT = 2


@dataclass(frozen=True)
class HaikuSettings:
    haiku_api_key: str


@dataclass(frozen=True)
class Spoken:
    person: str
    language: SpokenLanguage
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
    voice: int
    text: str
    start: float
    end: float
    shown_at: float


@dataclass(frozen=True)
class ShownIn:
    language: LanguageCode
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
    read_in: LanguageCode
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
class Step:
    does: str
    seconds: float
    on_the_gpu_seconds: float


@dataclass(frozen=True)
class Gauges:
    gpu_busy: tuple[float, ...]
    cores_used: float


@dataclass(frozen=True)
class Ask:
    asked: AskedFor
    began: float
    seconds: float
    sound_seconds: float
    steps: tuple[Step, ...]
    replayed_seconds: tuple[float, ...]
    replays_that_differ: int


@dataclass(frozen=True)
class RoomTimed:
    room: str
    machine: str
    gauges: Gauges
    waits: tuple[float, ...]
    asks: tuple[Ask, ...]


@dataclass(frozen=True)
class Recorded:
    room: Room
    sound: npt.NDArray[np.int16]


class StoredRoom:
    def __init__(self, path: Path) -> None:
        self.name = path.stem
        self.recording = (path.with_suffix(".flac"), path.with_suffix(".json"))
        self.played_file = path.with_suffix(".played")
        self.timed_file = path.with_suffix(".timed")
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

    def keep_timed(self, times: RoomTimed) -> None:
        self.timed_file.write_text(written(times))

    def keep_read(self, read: Read) -> None:
        self._read_file.write_text(written(read))
