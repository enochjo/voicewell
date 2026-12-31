import dataclasses
import logging
import sys
import typing
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime

__all__ = ["as_environment", "log_to_output", "mistakes_in", "read_settings"]


class _Settings(typing.Protocol):
    __dataclass_fields__: typing.ClassVar[dict[str, dataclasses.Field[object]]]


@dataclass(frozen=True)
class _Problem:
    says: str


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
    if mistakes := mistakes_in(environment, a):
        sys.exit("The program can't start: " + "; ".join(mistakes.values()) + ".")
    return a(**_values(environment, a))


def mistakes_in(environment: Mapping[str, str], a: type[_Settings]) -> Mapping[str, str]:
    values = _values(environment, a)
    return {name.upper(): value.says for name, value in values.items() if isinstance(value, _Problem)}


def _values(environment: Mapping[str, str], a: type[_Settings]) -> Mapping[str, object]:
    types = typing.get_type_hints(a)
    return {
        field.name: _value(field.name.upper(), types[field.name], environment)
        for field in dataclasses.fields(a)
        if field.default is dataclasses.MISSING or field.name.upper() in environment
    }


def as_environment(settings: _Settings) -> dict[str, str]:
    return {field.name.upper(): _as_text(getattr(settings, field.name)) for field in dataclasses.fields(settings)}


def _as_text(value: object) -> str:
    if value is None:
        return ""
    return value.isoformat() if isinstance(value, datetime) else str(value)


def _value(name: str, hint: object, environment: Mapping[str, str]) -> object:
    may_be_blank = hint == str | None
    if not (text := environment.get(name, "").strip()):
        return None if may_be_blank else _Problem(f"{name} is missing")
    if may_be_blank:
        return text
    holds = hint.__supertype__ if isinstance(hint, typing.NewType) else hint
    holds = holds.__value__ if isinstance(holds, typing.TypeAliasType) else holds
    if typing.get_origin(holds) is typing.Literal:
        words = typing.get_args(holds)
        return text if text in words else _Problem(f"{name} isn't one of {', '.join(words)}")
    assert holds in _FROM_TEXT, f"a setting can't be of type {holds}"
    try:
        return _FROM_TEXT[holds].read(text)
    except ValueError:
        return _Problem(f"{name} isn't {_FROM_TEXT[holds].named}")
