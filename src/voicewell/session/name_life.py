from collections.abc import Callable
from dataclasses import dataclass, replace

from voicewell.shared.desk_link import VoiceId


@dataclass(frozen=True)
class Remembered:
    person: VoiceId


@dataclass(frozen=True)
class NamedForNow:
    text: str
    people: tuple[VoiceId, ...]


type NameNow = Remembered | NamedForNow


@dataclass(frozen=True)
class Recognised:
    person: VoiceId


@dataclass(frozen=True)
class CalledForNow:
    text: str
    people: tuple[VoiceId, ...]


@dataclass(frozen=True)
class IsNot:
    person: VoiceId
    called: str


type NameHappening = Recognised | CalledForNow | IsNot


def after(name: NameNow | None, happened: NameHappening) -> NameNow | None:
    then: NameNow | None
    match name:
        case None:
            then = _after_no_name(happened)
        case Remembered():
            then = _after_remembered(name, happened)
        case NamedForNow():
            then = _after_named_for_now(name, happened)
    return then


def _after_no_name(happened: NameHappening) -> Remembered | NamedForNow | None:
    match happened:
        case Recognised(person):
            return Remembered(person)
        case CalledForNow(text, people):
            return NamedForNow(text, people)
        case IsNot():
            return None


def _after_remembered(name: Remembered, happened: NameHappening) -> Remembered | NamedForNow:
    match happened:
        case Recognised(person):
            return Remembered(person)
        case CalledForNow(text, people):
            return NamedForNow(text, people)
        case IsNot(person, called):
            return NamedForNow(called, ()) if person == name.person else name


def _after_named_for_now(name: NamedForNow, happened: NameHappening) -> Remembered | NamedForNow:
    match happened:
        case Recognised(person):
            return Remembered(person)
        case CalledForNow(text, people):
            return NamedForNow(text, people)
        case IsNot(person):
            return replace(name, people=tuple(other for other in name.people if other != person))


def people_of(name: NameNow | None) -> tuple[VoiceId, ...]:
    match name:
        case None:
            return ()
        case Remembered(person):
            return (person,)
        case NamedForNow(people=people):
            return people


def person_remembered(name: NameNow | None) -> VoiceId | None:
    match name:
        case Remembered(person):
            return person
        case None | NamedForNow():
            return None


def text_of(name: NameNow, name_of: Callable[[VoiceId], str]) -> str:
    match name:
        case Remembered(person):
            return name_of(person)
        case NamedForNow(text):
            return text
