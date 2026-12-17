"""The one settings reader: a program's settings, and the Config it plays, are all read and checked when it starts
(CODING_STANDARDS.md)."""

import dataclasses
import sys
import typing
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal, InvalidOperation

if typing.TYPE_CHECKING:
    from _typeshed import DataclassInstance

from voicewell.settings.config import (
    SHIPPED_CONFIG,
    Config,
    ConfigProblems,
    TranslationSection,
    WordsAndLines,
    read_config,
    shipped_config,
)

__all__ = [
    "SHIPPED_CONFIG",
    "Config",
    "ConfigProblems",
    "TranslationSection",
    "WordsAndLines",
    "as_environment",
    "read_config",
    "read_settings",
    "shipped_config",
]


@typing.overload
def read_settings[A: DataclassInstance](environment: Mapping[str, str], a: type[A], /) -> A: ...
@typing.overload
def read_settings[A: DataclassInstance, B: DataclassInstance](
    environment: Mapping[str, str], a: type[A], b: type[B], /
) -> tuple[A, B]: ...
@typing.overload
def read_settings[A: DataclassInstance, B: DataclassInstance, C: DataclassInstance](
    environment: Mapping[str, str], a: type[A], b: type[B], c: type[C], /
) -> tuple[A, B, C]: ...
def read_settings(environment: Mapping[str, str], *kinds: type[typing.Any]) -> typing.Any:
    """Each of `kinds`, its fields read from `environment` by their names in capitals, as `str`, `Decimal` or `datetime`;
    a tuple for more than one. Any missing, empty or unreadable stops the program at once, naming each but no value."""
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
            problems.append(f"{name} is missing")
            continue
        if types[field.name] is str:
            values[field.name] = text
            continue
        if types[field.name] is datetime:
            try:
                values[field.name] = datetime.fromisoformat(text)
            except ValueError:
                problems.append(f"{name} isn't a time")
            continue
        assert types[field.name] is Decimal, f"a setting can't be of type {types[field.name]}"
        try:
            values[field.name] = Decimal(text)
        except InvalidOperation:
            problems.append(f"{name} isn't a number")
    return None if len(problems) > before else kind(**values)
