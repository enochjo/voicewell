"""The one settings reader: a program's settings are all read and checked when it starts (CODING_STANDARDS.md)."""

import dataclasses
import sys
import typing
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

if typing.TYPE_CHECKING:
    from _typeshed import DataclassInstance

__all__ = ["as_environment", "read_settings"]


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
    """Reads every field of each dataclass in `kinds` from `environment`, where each is named by its field's name in
    capitals: one kind's settings alone, or a tuple of every kind's, in the order given.

    A field typed `str` takes the text as it is, and a field typed `Decimal` takes a number, such as dollars.
    When any setting of any kind is missing, empty or not a number where one is due, it stops the program before any
    work, saying "The program can't start:" and naming every one of them, and never a value.
    """
    problems: list[str] = []
    read = [_read(kind, environment, problems) for kind in kinds]
    if problems:
        sys.exit("The program can't start: " + "; ".join(problems) + ".")
    return read[0] if len(read) == 1 else tuple(read)


def as_environment(settings: "DataclassInstance") -> dict[str, str]:
    """`settings` as the variables `read_settings` reads them from, each by its field's name in capitals, such as
    for a program another one starts."""
    return {field.name.upper(): str(getattr(settings, field.name)) for field in dataclasses.fields(settings)}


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
        assert types[field.name] is Decimal, f"a setting can't be of type {types[field.name]}"
        try:
            values[field.name] = Decimal(text)
        except InvalidOperation:
            problems.append(f"{name} isn't a number")
    return None if len(problems) > before else kind(**values)
