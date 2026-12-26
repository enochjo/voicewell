from dataclasses import dataclass
from pathlib import Path

from voicewell.benchmark.machine import Stopped
from voicewell.session.config import SHIPPED_CONFIG, Config, ConfigProblems, read_config, shipped_config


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
    def the_shipped() -> "PlayedConfig":
        return PlayedConfig(None, SHIPPED_CONFIG.read_text(), shipped_config(), shipped=True)

    @staticmethod
    def read(file: Path) -> "PlayedConfig":
        if not file.is_file():
            raise Stopped(f"There is no Config file {file}.")
        text = file.read_text(encoding="utf-8")
        try:
            config = read_config(text)
        except ConfigProblems as problems:
            raise Stopped(problems.said(f"The Config {file.name}")) from problems
        return PlayedConfig(file.name, text, config, shipped=config == shipped_config())
