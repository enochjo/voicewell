from dataclasses import dataclass

__all__ = ["Caption", "Played", "Room", "RoomPhone", "ShownIn", "Spoken"]


@dataclass(frozen=True)
class Spoken:
    person: str
    language: str
    text: str
    start: float
    end: float


@dataclass(frozen=True)
class RoomPhone:
    delay_seconds: float
    jitter_seconds: float


@dataclass(frozen=True)
class Room:
    phones: tuple[RoomPhone, ...]
    spoken: tuple[Spoken, ...]


@dataclass(frozen=True)
class Caption:
    voice: int
    text: str
    hearings: tuple[str, ...]
    start: float
    end: float
    shown_at: float


@dataclass(frozen=True)
class ShownIn:
    language: str
    captions: tuple[Caption, ...]


@dataclass(frozen=True)
class Played:
    room: str
    spoken: tuple[Spoken, ...]
    shown: tuple[ShownIn, ...]
