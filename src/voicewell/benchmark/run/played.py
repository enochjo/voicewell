from dataclasses import dataclass
from pathlib import Path

from voicewell.benchmark.machine import Stopped
from voicewell.session.config import SHIPPED_CONFIG, Config, ConfigProblems, read_config


@dataclass(frozen=True)
class PlayedOn:
    commit: str
    unsaved_changes: bool


@dataclass(frozen=True)
class PlayedConfig:
    name: str | None
    text: str
    config: Config
    shipped: bool

    @staticmethod
    def read(file: Path | None) -> "PlayedConfig":
        shipped_text, shipped = _read(SHIPPED_CONFIG, f"The shipped Config, {_SHIPPED_IN_THE_CODE},")
        if file is None:
            return PlayedConfig(None, shipped_text, shipped, shipped=True)
        if not file.is_file():
            raise Stopped(f"There is no Config file {file}.")
        text, config = _read(file, f"The Config {file.name}")
        return PlayedConfig(file.name, text, config, shipped=config == shipped)


_SHIPPED_IN_THE_CODE = SHIPPED_CONFIG.relative_to(SHIPPED_CONFIG.parents[3])


def _read(file: Path, called: str) -> tuple[str, Config]:
    text = file.read_text()
    try:
        config = read_config(text)
    except ConfigProblems as problems:
        raise Stopped(problems.said(called)) from problems
    return text, config
