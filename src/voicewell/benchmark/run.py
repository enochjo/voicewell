"""A run of one benchmark: played once, by the working copy and a Config, across the 2×2's Conditions inside one turn of
the Mac, and kept as a run folder holding what it played, a copy of its Config, and its comparison with the last run,
the last kept whole run of the same part and Translation direction. Old code is never played. The folder is kept only if
whole."""

import contextlib
import json
import shutil
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voicewell.benchmark.comparison import CONFIG_PLAYED, RESULTS, compared_with, last_run
from voicewell.benchmark.conditions import Conditions, PlayedRun
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.part import Benchmark
from voicewell.benchmark.stopped import Stopped
from voicewell.settings import SHIPPED_CONFIG, Config, ConfigProblems, read_config
from voicewell.transcript import Dials

# The copy of the Config a run played, kept in its run folder.
_CONFIG = "config.toml"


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
    def read(file: Path | None, refits: bool) -> "PlayedConfig":
        """The Config in `file`, or the shipped Config for None, played refitting the speaker scorer if `refits`, else
        with the shipped Coefficients. Raises Stopped, in one line, naming the Config and each of its problems."""
        shipped_text, shipped = _read(SHIPPED_CONFIG, f"The shipped Config, {_SHIPPED_IN_THE_CODE},", refits)
        if file is None:
            return PlayedConfig(None, shipped_text, shipped, True)
        if not file.is_file():
            raise Stopped(f"There is no Config file {file}.")
        text, config = _read(file, f"The Config {file.name}", refits)
        return PlayedConfig(file.name, text, config, config == shipped)


# Where the shipped Config is kept, as the owner finds it.
_SHIPPED_IN_THE_CODE = SHIPPED_CONFIG.relative_to(SHIPPED_CONFIG.parents[2])


def _read(file: Path, called: str, refits: bool) -> tuple[str, Config]:
    """The text in `file` and the Config it writes, called `called` in what is said, played refitting the speaker scorer
    if `refits`. Raises Stopped, in one line, naming each problem."""
    text = file.read_text()
    try:
        config = read_config(text)
        if not refits:
            Dials.of(config)
    except ConfigProblems as problems:
        raise Stopped(problems.said(called)) from problems
    return text, config


def play(mac: Mac, conditions: Conditions, benchmark: Benchmark[Any], commit: PlayedOn, config: PlayedConfig) -> Path:
    """Plays `benchmark` in `conditions` by its working copy at `commit` and `config`, compares it with the last run,
    and returns its run folder. Raises Stopped, keeping nothing, in one sentence, when it can't play."""
    # The run's own time runs from here to its comparison, but for waiting its turn.
    started = mac.clock.now()
    expected = conditions.prepared(mac, benchmark, config.config)
    print(expected.said, flush=True)
    if expected.warning is not None:
        print(expected.warning, flush=True)
    readied = mac.clock.now() - started
    metrics = benchmark.metrics
    identity = metrics.identity
    name = f"{started:%Y-%m-%d-%H%M}-{identity.name}"
    with mac.turn(name):
        # Found inside the turn, so a run kept by another checkout meanwhile is the last run.
        last = last_run(mac.runs, identity)
        folder = mac.new_folder(mac.runs, name)
        with _kept_only_if_whole(folder):
            # The clock starts once playing starts, inside the turn, so waiting for it isn't counted.
            began = mac.clock.now()
            played = conditions.played(mac, benchmark, began, config.config)
            took = (mac.clock.now() - began).total_seconds()
            # What a run's results keep of what it played: its part, any direction, and its Source language.
            results: dict[str, Any] = identity.kept() | {"languages": benchmark.source}
            results |= {CONFIG_PLAYED: {"name": config.name, "shipped": config.shipped}}
            _kept(folder, played, results | {"started_at": began.isoformat(), "took_seconds": took}, commit)
            (folder / _CONFIG).write_text(config.text)
            compared_with(folder, last, readied.total_seconds() + took, metrics)
    return folder


@contextlib.contextmanager
def _kept_only_if_whole(folder: Path) -> Iterator[None]:
    """Removes `folder` if the block raises, so a run that stopped keeps nothing."""
    try:
        yield
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def _kept(folder: Path, played: PlayedRun, results: Mapping[str, Any], commit: PlayedOn) -> None:
    """Keeps `played` in `folder`: in its results `results` first, then the code it played, `commit`, and each file
    beside."""
    (folder / RESULTS).write_text(json.dumps({**results, **vars(commit), **played.results}, indent=1) + "\n")
    for name, text in played.beside.items():
        (folder / name).write_text(text)
