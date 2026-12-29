from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.benchmark import MicOff, RoomPhone, Stopped
from voicewell.shared.languages import SPEAKABLE, Language
from voicewell.shared.wire import read_by_name

__all__ = ["Line", "Person", "Script", "read_script"]


@dataclass(frozen=True)
class Person:
    name: str
    language: Language
    sounds_like: str
    by_phone: int


@dataclass(frozen=True)
class Line:
    after_seconds: float
    person: Person
    text: str


@dataclass(frozen=True)
class Script:
    name: str
    text: str
    phones: tuple[RoomPhone, ...]
    people: tuple[Person, ...]
    lines: tuple[Line, ...]


@dataclass(frozen=True)
class _PhoneRow:
    phone: str
    late: float
    jitter: float
    muted: str


@dataclass(frozen=True)
class _PersonRow:
    person: str
    language: Language
    sounds_like: str
    by_phone: str


@dataclass(frozen=True)
class _LineRow:
    after: float
    person: str
    says: str


def read_script(path: Path) -> Script:
    text = path.read_text(encoding="utf-8")
    try:
        phones, people, lines = text.strip().split("\n\n")
        heard_on = _rows(phones, _PhoneRow)
        numbers = [row.phone for row in heard_on]
        by_name = {row.person: _person(row, numbers) for row in _rows(people, _PersonRow)}
        _refuse_a_shared_recording(tuple(by_name.values()))
        return Script(
            path.stem,
            text=text,
            phones=tuple(_phone(row) for row in heard_on),
            people=tuple(by_name.values()),
            lines=tuple(Line(row.after, by_name[row.person], row.says) for row in _rows(lines, _LineRow)),
        )
    except KeyError as unknown:
        raise Stopped(f"{path} can't be made into a Room: it doesn't say what {unknown} is.") from unknown
    except ValueError as wrong:
        raise Stopped(f"{path} can't be made into a Room: {wrong}.") from wrong


def _rows[Row](table: str, a: type[Row]) -> list[Row]:
    heading, *rows = ([cell.strip() for cell in line.split("|")] for line in table.splitlines())
    names = [name.replace(" ", "_") for name in heading]
    return [read_by_name(dict(zip(names, row, strict=True)), a) for row in rows]


def _phone(row: _PhoneRow) -> RoomPhone:
    spells = [spell.split("-") for spell in row.muted.split(",") if spell.strip()]
    return RoomPhone(
        row.late,
        jitter_seconds=row.jitter,
        mic_off=tuple(MicOff(float(start), end=float(end)) for start, end in spells),
    )


def _person(row: _PersonRow, phones: Sequence[str]) -> Person:
    language = next((each for each in SPEAKABLE if each == row.language), None)
    if language is None:
        raise ValueError(f"a session can't hear {row.language}, which {row.person} speaks")
    return Person(row.person, language, sounds_like=row.sounds_like, by_phone=phones.index(row.by_phone))


def _refuse_a_shared_recording(people: Sequence[Person]) -> None:
    heard: dict[str, str] = {}
    for person in people:
        if (other := heard.setdefault(person.sounds_like, person.name)) != person.name:
            raise ValueError(f"{other} and {person.name} would sound like one person, {person.sounds_like}")
