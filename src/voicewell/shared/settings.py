import dataclasses
import logging
import sys
import typing
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime

__all__ = ["as_environment", "log_to_output", "read_settings"]


class _Settings(typing.Protocol):
    __dataclass_fields__: typing.ClassVar[dict[str, dataclasses.Field[object]]]


@dataclass(frozen=True)
class _Problems:
    each: tuple[str, ...]


@dataclass(frozen=True)
class _FromText:
    read: Callable[[str], object]
    named: str


_FROM_TEXT: Mapping[object, _FromText] = {
    str: _FromText(str, "text"),
    int: _FromText(int, "a whole number"),
    datetime: _FromText(datetime.fromisoformat, "a time"),
}


def log_to_output(level: int) -> None:
    logging.basicConfig()
    logging.getLogger("voicewell").setLevel(level)


def read_settings[A: _Settings](environment: Mapping[str, str], a: type[A]) -> A:
    read = _read(a, environment)
    if isinstance(read, _Problems):
        sys.exit("The program can't start: " + "; ".join(read.each) + ".")
    return read


def as_environment(settings: _Settings) -> dict[str, str]:
    return {field.name.upper(): _as_text(getattr(settings, field.name)) for field in dataclasses.fields(settings)}


def _as_text(value: object) -> str:
    return value.isoformat() if isinstance(value, datetime) else str(value)


def _read[A: _Settings](kind: type[A], environment: Mapping[str, str]) -> A | _Problems:
    types = typing.get_type_hints(kind)
    values = {field.name: _value(field, types[field.name], environment) for field in dataclasses.fields(kind)}
    problems = [problem for value in values.values() if isinstance(value, _Problems) for problem in value.each]
    return _Problems(tuple(problems)) if problems else kind(**values)


def _value(field: dataclasses.Field[object], hint: object, environment: Mapping[str, str]) -> object:
    if isinstance(hint, type) and dataclasses.is_dataclass(hint):
        return _read(hint, environment)
    name = field.name.upper()
    text = environment.get(name, "").strip()
    if not text:
        return _Problems((f"{name} is missing",)) if field.default is dataclasses.MISSING else field.default
    holds = hint.__supertype__ if isinstance(hint, typing.NewType) else hint
    assert holds in _FROM_TEXT, f"a setting can't be of type {holds}"
    try:
        return _FROM_TEXT[holds].read(text)
    except ValueError:
        return _Problems((f"{name} isn't {_FROM_TEXT[holds].named}",))
