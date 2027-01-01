from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.benchmark import MicOff, RoomPhone, Stopped
from voicewell.shared.languages import SPEAKABLE, SpokenLanguage

__all__ = ["Line", "Person", "Script", "read_script"]


@dataclass(frozen=True)
class Person:
    name: str
    language: SpokenLanguage
    sounds_like: str
    by_phone: int


@dataclass(frozen=True)
class Line:
    after: float
    person: Person
    text: str


@dataclass(frozen=True)
class Script:
    name: str
    text: str
    phones: tuple[RoomPhone, ...]
    people: tuple[Person, ...]
    lines: tuple[Line, ...]


def read_script(path: Path) -> Script:
    text = path.read_text(encoding="utf-8")
    try:
        phones, people, lines = (_rows(table) for table in text.strip().split("\n\n"))
        numbers = [row["phone"] for row in phones]
        by_name = {row["person"]: _person(row, numbers) for row in people}
        _refuse_a_shared_recording(tuple(by_name.values()))
        return Script(
            path.stem,
            text,
            tuple(_phone(row) for row in phones),
            tuple(by_name.values()),
            tuple(Line(float(row["after"]), by_name[row["person"]], row["says"]) for row in lines),
        )
    except KeyError as unknown:
        raise Stopped(f"{path} can't be made into a Room: it doesn't say what {unknown} is.") from unknown
    except ValueError as wrong:
        raise Stopped(f"{path} can't be made into a Room: {wrong}.") from wrong


def _rows(table: str) -> list[Mapping[str, str]]:
    heading, *rows = ([cell.strip() for cell in line.split("|")] for line in table.splitlines())
    return [dict(zip(heading, row, strict=True)) for row in rows]


def _phone(row: Mapping[str, str]) -> RoomPhone:
    spells = [spell.split("-") for spell in row["muted"].split(",") if spell.strip()]
    return RoomPhone(
        float(row["late"]), float(row["jitter"]), tuple(MicOff(float(start), float(end)) for start, end in spells)
    )


def _person(row: Mapping[str, str], phones: Sequence[str]) -> Person:
    language = next((code for code in SPEAKABLE if code == row["language"]), None)
    if language is None:
        raise ValueError(f"a session can't hear {row['language']}, which {row['person']} speaks")
    return Person(row["person"], language, row["sounds like"], phones.index(row["by phone"]))


def _refuse_a_shared_recording(people: Sequence[Person]) -> None:
    heard: dict[str, str] = {}
    for person in people:
        if (other := heard.setdefault(person.sounds_like, person.name)) != person.name:
            raise ValueError(f"{other} and {person.name} would sound like one person, {person.sounds_like}")
