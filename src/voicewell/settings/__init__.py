"""The one settings reader: a program's settings are all read and checked when it starts (CODING_STANDARDS.md)."""

import dataclasses
import typing
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

if typing.TYPE_CHECKING:
    from _typeshed import DataclassInstance

__all__ = ["SettingsError", "read_settings"]


class SettingsError(Exception):
    """One or more settings are missing or wrong. The message names every one of them, and never a value."""


def read_settings[Settings: DataclassInstance](kind: type[Settings], environment: Mapping[str, str]) -> Settings:
    """Reads every field of the dataclass `kind` from `environment`, where each is named by its field's name in capitals.

    A field typed `str` takes the text as it is, and a field typed `Decimal` takes a number, such as dollars.
    Raises SettingsError, naming each one, when any setting is missing, empty or not a number where one is due,
    so a program that reads its settings first stops before any work.
    """
    types = typing.get_type_hints(kind)
    values: dict[str, object] = {}
    problems = []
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
    if problems:
        raise SettingsError("The program can't start: " + "; ".join(problems) + ".")
    return kind(**values)
