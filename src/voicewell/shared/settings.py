import dataclasses
import logging
import sys
import typing
from collections.abc import Mapping
from datetime import datetime

__all__ = ["as_environment", "log_to_output", "read_settings"]


class _Settings(typing.Protocol):
    __dataclass_fields__: typing.ClassVar[dict[str, dataclasses.Field[object]]]


def log_to_output(level: int) -> None:
    logging.basicConfig()
    logging.getLogger("voicewell").setLevel(level)


@typing.overload
def read_settings[A: _Settings](environment: Mapping[str, str], a: type[A], /) -> A: ...
@typing.overload
def read_settings[A: _Settings, B: _Settings](
    environment: Mapping[str, str], a: type[A], b: type[B], /
) -> tuple[A, B]: ...
def read_settings(environment: Mapping[str, str], *kinds: type[_Settings]) -> object:
    problems: list[str] = []
    read = [_read(kind, environment, problems) for kind in kinds]
    if problems:
        sys.exit("The program can't start: " + "; ".join(problems) + ".")
    return read[0] if len(read) == 1 else tuple(read)


def as_environment(settings: _Settings) -> dict[str, str]:
    return {field.name.upper(): _as_text(getattr(settings, field.name)) for field in dataclasses.fields(settings)}


def _as_text(value: object) -> str:
    return value.isoformat() if isinstance(value, datetime) else str(value)


def _plain(hint: object) -> object:
    return hint.__supertype__ if isinstance(hint, typing.NewType) else hint


def _read[A: _Settings](kind: type[A], environment: Mapping[str, str], problems: list[str]) -> A | None:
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
        holds = _plain(types[field.name])
        if holds is str:
            values[field.name] = text
            continue
        if holds is int:
            try:
                values[field.name] = int(text)
            except ValueError:
                problems.append(f"{name} isn't a whole number")
            continue
        assert holds is datetime, f"a setting can't be of type {holds}"
        try:
            values[field.name] = datetime.fromisoformat(text)
        except ValueError:
            problems.append(f"{name} isn't a time")
    return None if len(problems) > before else kind(**values)
