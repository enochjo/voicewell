import argparse
import dataclasses
import logging
import sys
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import ClassVar, NoReturn, Protocol

from voicewell.shared.keys import Key
from voicewell.shared.wire import NotRead, read_by_name, read_words

__all__ = ["as_environment", "log_to_output", "read_command", "read_settings"]


class _Settings(Protocol):
    __dataclass_fields__: ClassVar[dict[str, dataclasses.Field[object]]]


def log_to_output(level: int) -> None:
    logging.basicConfig()
    logging.getLogger("voicewell").setLevel(level)


def read_settings[A: _Settings](environment: Mapping[str, str], a: type[A]) -> A:
    texts = {field.name: environment.get(field.name.upper()) for field in dataclasses.fields(a)}
    given = {name: text.strip() for name, text in texts.items() if text is not None}

    def refuse(told: NotRead) -> NoReturn:
        wrong = "; ".join(f"{name.upper()} {why}" for name, why in told.wrong.items())
        sys.exit(f"The program can't start: {wrong}.")

    return _read_or(refuse, lambda: read_by_name({name: text for name, text in given.items() if text}, a))


def read_command[A](parser: argparse.ArgumentParser, words: argparse.Namespace, a: type[A]) -> A:
    return _read_or(lambda told: parser.error(str(told)), lambda: read_words(words, a))


def _read_or[A](refuse: Callable[[NotRead], NoReturn], read: Callable[[], A]) -> A:
    try:
        return read()
    except NotRead as told:
        refuse(told)


def as_environment(settings: _Settings) -> dict[str, str]:
    return {field.name.upper(): _as_text(getattr(settings, field.name)) for field in dataclasses.fields(settings)}


def _as_text(value: object) -> str:
    if isinstance(value, Key):
        return value.in_the_clear
    return value.isoformat() if isinstance(value, datetime) else str(value)
