import dataclasses
import tomllib
import typing
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

__all__ = [
    "SHIPPED_CONFIG",
    "CaptionEntries",
    "Config",
    "ConfigProblems",
    "TurnEntries",
    "VoiceEntries",
    "read_config",
    "shipped_config",
]

SHIPPED_CONFIG = Path(__file__).with_name("config.toml")


type _Limit[Value] = dict[str, str | Callable[[Value], bool]]


def _held_to(limit: str, keeps: Callable[[float], bool]) -> _Limit[float]:
    return {"limit": limit, "keeps": keeps}


def _between(least: float, *, most: float) -> _Limit[float]:
    return _held_to(f"from {least:g} to {most:g}", lambda value: least <= value <= most)


def _at_least(least: float) -> _Limit[float]:
    return _held_to(f"at least {least:g}", lambda value: least <= value)


def _over(least: float) -> _Limit[float]:
    return _held_to(f"over {least:g}", lambda value: value > least)


@dataclass(frozen=True)
class TurnEntries:
    talking: float = field(metadata=_between(0.0, most=1.0))
    shortest_seconds: float = field(metadata=_at_least(0.0))
    pause_seconds: float = field(metadata=_over(0.0))
    long_seconds: float = field(metadata=_over(0.0))
    pause_seconds_when_long: float = field(metadata=_over(0.0))
    longest_seconds: float = field(metadata=_between(1.0, most=30.0))
    carries_on_within_seconds: float = field(metadata=_at_least(0.0))
    carries_on_until_seconds: float = field(metadata=_at_least(0.0))
    shown_after_seconds: float = field(metadata=_at_least(0.0))
    clearer_by_decibels: float = field(metadata=_at_least(0.0))
    heard_already: float = field(metadata=_between(0.0, most=1.0))
    same_speech: float = field(metadata=_between(-1.0, most=1.0))
    phones_apart_seconds: float = field(metadata=_at_least(0.0))


@dataclass(frozen=True)
class VoiceEntries:
    one_person: float = field(metadata=_between(-1.0, most=1.0))
    surely_them: float = field(metadata=_between(-1.0, most=1.0))
    like_nobody: float = field(metadata=_between(-1.0, most=1.0))
    little_seconds: float = field(metadata=_at_least(0.0))
    telling_seconds: float = field(metadata=_at_least(0.0))


@dataclass(frozen=True)
class CaptionEntries:
    model: str
    most_tokens: int = field(metadata=_between(1, most=1_000_000))
    turns_before: int = field(metadata=_between(0, most=1000))
    time_limit_seconds: float = field(metadata=_over(0.0))
    as_heard_likeness: float = field(metadata=_between(0.0, most=1.0))
    sure_likeness: float = field(metadata=_between(0.0, most=1.0))
    instructions: str


@dataclass(frozen=True)
class Config:
    turns: TurnEntries
    voices: VoiceEntries
    captions: CaptionEntries


class ConfigProblems(ValueError):
    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = tuple(problems)
        super().__init__(self.said("The Config"))

    def said(self, config: str) -> str:
        return f"{config} can't be played: {'; '.join(self.problems)}."


def read_config(file: Path) -> Config:
    try:
        read = tomllib.loads(file.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as unreadable:
        raise ConfigProblems([f"its text can't be read ({unreadable})"]) from unreadable
    config = _section(Config, read, at="")
    if isinstance(config, _Unreadable):
        raise ConfigProblems(config.problems)
    assert isinstance(config, Config)
    return config


def shipped_config() -> Config:
    return read_config(SHIPPED_CONFIG)


@dataclass(frozen=True)
class _Unreadable:
    problems: tuple[str, ...]


def _section(kind: type, table: Mapping[str, object], *, at: str) -> object:
    hints = typing.get_type_hints(kind)
    fields = {each.name: each for each in dataclasses.fields(kind)}
    unknown = "a section" if not at else "an entry"
    problems = [f"{at}{name} isn't {unknown} a Config holds" for name in sorted(table.keys() - fields.keys())]
    values: dict[str, object] = {}
    for name, each in fields.items():
        match _entry(hints[name], value=table.get(name), entry=each, at=f"{at}{name}"):
            case _Unreadable(more):
                problems += more
            case value:
                values[name] = value
    return _Unreadable(tuple(problems)) if problems else kind(**values)


def _entry(hint: object, *, value: object, entry: dataclasses.Field[object], at: str) -> object:
    if value is None:
        return _Unreadable((f"{at} is missing",))
    if isinstance(hint, type) and dataclasses.is_dataclass(hint):
        if isinstance(value, dict):
            return _section(hint, value, at=f"{at}.")
        return _Unreadable((f"{at} should be a section",))
    if (problem := _wrong(hint, value=value, entry=entry)) is not None:
        return _Unreadable((f"{at} {problem}",))
    return float(value) if hint is float and isinstance(value, int) else value


def _wrong(hint: object, *, value: object, entry: dataclasses.Field[object]) -> str | None:
    numeric = isinstance(value, int | float) and not isinstance(value, bool)
    if hint is float and not numeric:
        return f"should be a number, not {value!r}"
    if hint is int and (not isinstance(value, int) or isinstance(value, bool)):
        return f"should be a whole number, not {value!r}"
    if hint is str and not isinstance(value, str):
        return f"should be text, not {value!r}"
    if entry.metadata and not entry.metadata["keeps"](value):
        return f"should be {entry.metadata['limit']}, not {value!r}"
    return None
