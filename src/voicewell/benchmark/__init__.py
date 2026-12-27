from dataclasses import dataclass

__all__ = ["Caption", "Played", "Screen", "Spoken"]


@dataclass(frozen=True)
class Spoken:
    person: str
    language: str
    text: str
    start: float
    end: float


@dataclass(frozen=True)
class Caption:
    voice: int
    text: str
    hearings: tuple[str, ...]
    start: float
    end: float
    shown_at: float


@dataclass(frozen=True)
class Screen:
    language: str
    captions: tuple[Caption, ...]


@dataclass(frozen=True)
class Played:
    room: str
    spoken: tuple[Spoken, ...]
    screens: tuple[Screen, ...]
