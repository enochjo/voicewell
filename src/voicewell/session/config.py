import dataclasses
import hashlib
import json
import tomllib
import typing
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

__all__ = [
    "SHIPPED_CONFIG",
    "Config",
    "ConfigProblems",
    "TranslationSection",
    "WordsAndLines",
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


def _one_of(*values: str) -> _Limit[str]:
    return {"limit": f"one of {', '.join(map(repr, values))}", "keeps": lambda value: value in values}


@dataclass(frozen=True)
class WordsAndLines:
    line_pause_seconds: float = field(metadata=_over(0.0))
    longest_line_seconds: float = field(metadata=_over(0.0))
    kept_guesses: int = field(metadata=_at_least(1))
    beam: int = field(metadata=_at_least(1))
    turns_remembered_seconds: float = field(metadata=_over(0.0))


@dataclass(frozen=True)
class TranslationSection:
    bubble_pause_seconds: float = field(metadata=_between(0.0, most=60.0))
    longest_bubble_seconds: float = field(metadata=_between(0.0, most=600.0))
    other_language_seconds: float = field(metadata=_between(0.0, most=60.0))
    request_after_seconds: float = field(metadata=_between(0.0, most=60.0))
    time_limit_seconds: float = field(metadata=_between(0.0, most=600.0))
    meeting_seconds: float = field(metadata=_between(0.0, most=3600.0))
    model: str
    most_tokens: int = field(metadata=_between(1, most=1_000_000))
    thinking: str = field(metadata=_one_of("disabled", "adaptive"))
    repeat_least_letters: int = field(metadata=_between(0, most=1000))
    repeat_likeness: float = field(metadata=_between(0.0, most=1.0))
    shared_script_sureness: float = field(metadata=_between(0.0, most=1.0))
    translating_instructions: str


@dataclass(frozen=True)
class HowARunPlays:
    players: int = field(metadata=_between(1, most=8))
    clips_a_player_plays_at_once: int = field(metadata=_between(1, most=20))


@dataclass(frozen=True)
class Config:
    words_and_lines: WordsAndLines
    translation: TranslationSection
    how_a_run_plays: HowARunPlays

    @property
    def transcript_fingerprint(self) -> str:
        entries = dataclasses.asdict(self.words_and_lines)
        return hashlib.sha256(json.dumps(entries, sort_keys=True).encode()).hexdigest()


class ConfigProblems(ValueError):
    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = tuple(problems)
        super().__init__(self.said("The Config"))

    def said(self, config: str) -> str:
        return f"{config} can't be played: {'; '.join(self.problems)}."


def read_config(text: str) -> Config:
    try:
        read = tomllib.loads(text)
    except tomllib.TOMLDecodeError as unreadable:
        raise ConfigProblems([f"its text can't be read ({unreadable})"]) from unreadable
    config = _section(Config, read, at="")
    if isinstance(config, _Unreadable):
        raise ConfigProblems(config.problems)
    assert isinstance(config, Config)
    return config


def shipped_config() -> Config:
    return read_config(SHIPPED_CONFIG.read_text())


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
