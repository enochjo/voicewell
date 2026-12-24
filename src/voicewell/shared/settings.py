"""What every program does as it starts: reads and checks all its settings at once, and sends its App log out."""

import dataclasses
import logging
import sys
import typing
from collections.abc import Mapping
from datetime import datetime

if typing.TYPE_CHECKING:
    from _typeshed import DataclassInstance

__all__ = ["as_environment", "log_to_output", "read_settings"]


def log_to_output(level: int = logging.INFO) -> None:
    """Sends the program's App log entries of `level` and above to its output, with the rest it prints. Each program calls
    it first, and nothing else sets logging up."""
    logging.basicConfig()
    logging.getLogger("voicewell").setLevel(level)


@typing.overload
def read_settings[A: DataclassInstance](environment: Mapping[str, str], a: type[A], /) -> A: ...
@typing.overload
def read_settings[A: DataclassInstance, B: DataclassInstance](
    environment: Mapping[str, str], a: type[A], b: type[B], /
) -> tuple[A, B]: ...
def read_settings(environment: Mapping[str, str], *kinds: type[typing.Any]) -> typing.Any:
    """Each of `kinds`, its fields read from `environment` by their names in capitals, as `str` or `datetime`; a tuple for
    more than one. Any unreadable, or missing with no default, stops the program at once, naming each but no value."""
    problems: list[str] = []
    read = [_read(kind, environment, problems) for kind in kinds]
    if problems:
        sys.exit("The program can't start: " + "; ".join(problems) + ".")
    return read[0] if len(read) == 1 else tuple(read)


def as_environment(settings: "DataclassInstance") -> dict[str, str]:
    """`settings` as environment variables, each by its field's name in capitals, such as for a program another one
    starts."""
    return {field.name.upper(): _as_text(getattr(settings, field.name)) for field in dataclasses.fields(settings)}


def _as_text(value: object) -> str:
    """`value` as `read_settings` reads it back."""
    return value.isoformat() if isinstance(value, datetime) else str(value)


def _read(kind: type[typing.Any], environment: Mapping[str, str], problems: list[str]) -> typing.Any:
    """`kind`'s settings from `environment`, or None after adding each of its problems to `problems`."""
    types = typing.get_type_hints(kind)
    values: dict[str, object] = {}
    before = len(problems)
    for field in dataclasses.fields(kind):
        name = field.name.upper()
        text = environment.get(name, "").strip()
        if not text:
            if field.default is dataclasses.MISSING:
                problems.append(f"{name} is missing")
            continue
        if types[field.name] is str:
            values[field.name] = text
            continue
        assert types[field.name] is datetime, f"a setting can't be of type {types[field.name]}"
        try:
            values[field.name] = datetime.fromisoformat(text)
        except ValueError:
            problems.append(f"{name} isn't a time")
    return None if len(problems) > before else kind(**values)
