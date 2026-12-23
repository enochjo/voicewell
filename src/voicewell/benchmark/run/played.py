"""What a run plays by: the code of a working copy, and a Config."""

from dataclasses import dataclass
from pathlib import Path

from voicewell.benchmark.stopped import Stopped
from voicewell.session.config import SHIPPED_CONFIG, Config, ConfigProblems, read_config


@dataclass(frozen=True)
class PlayedOn:
    """The code a run played: the commit its working copy was at, and whether it held unsaved changes besides."""

    commit: str
    unsaved_changes: bool


@dataclass(frozen=True)
class PlayedConfig:
    """The Config a run plays: its file's name, None for the shipped Config's; its text, as written; the Config it
    holds; and whether that is the shipped Config's."""

    name: str | None
    text: str
    config: Config
    shipped: bool

    @staticmethod
    def read(file: Path | None) -> "PlayedConfig":
        """The Config in `file`, or the shipped Config for None. Raises Stopped, in one line, naming the Config and each
        of its problems."""
        shipped_text, shipped = _read(SHIPPED_CONFIG, f"The shipped Config, {_SHIPPED_IN_THE_CODE},")
        if file is None:
            return PlayedConfig(None, shipped_text, shipped, True)
        if not file.is_file():
            raise Stopped(f"There is no Config file {file}.")
        text, config = _read(file, f"The Config {file.name}")
        return PlayedConfig(file.name, text, config, config == shipped)


# Where the shipped Config is kept, as the owner finds it.
_SHIPPED_IN_THE_CODE = SHIPPED_CONFIG.relative_to(SHIPPED_CONFIG.parents[3])


def _read(file: Path, called: str) -> tuple[str, Config]:
    """The text in `file` and the Config it writes, called `called` in what is said. Raises Stopped, in one line, naming
    each problem."""
    text = file.read_text()
    try:
        config = read_config(text)
    except ConfigProblems as problems:
        raise Stopped(problems.said(called)) from problems
    return text, config
