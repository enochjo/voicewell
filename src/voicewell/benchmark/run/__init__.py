"""A run of one benchmark: played once, by the working copy and a Config, across the 2×2's Conditions inside one turn of
the Mac, and kept as a run folder, compared with the last run, the last kept whole run of the same part and Translation
direction. Old code is never played. The folder is kept only if whole."""

import contextlib
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from voicewell.benchmark.mac import Mac
from voicewell.benchmark.parts import Benchmark
from voicewell.benchmark.run.conditions import Conditions
from voicewell.benchmark.run.folder import PlayedBy, RunFolder
from voicewell.benchmark.run.played import PlayedConfig, PlayedOn

__all__ = ["Conditions", "PlayedConfig", "PlayedOn", "RunFolder", "play"]


def play(mac: Mac, conditions: Conditions, benchmark: Benchmark[Any], commit: PlayedOn, config: PlayedConfig) -> Path:
    """Plays `benchmark` in `conditions` by its working copy at `commit` and `config`, compares it with the last run,
    and returns its run folder. Raises Stopped, keeping nothing, in one sentence, when it can't play."""
    # The run's own time runs from here to its comparison, but for waiting its turn.
    started = mac.clock.now()
    prepared = conditions.prepared(mac, benchmark, config.config)
    print(prepared.expected(), flush=True)
    readied = mac.clock.now() - started
    identity = benchmark.metrics.identity
    name = f"{started:%Y-%m-%d-%H%M}-{identity.name}"
    with mac.turn(name):
        # Found inside the turn, so a run kept by another checkout meanwhile is the last run.
        last = RunFolder.last(mac.runs, identity)
        folder = mac.new_folder(mac.runs, name)
        with _kept_only_if_whole(folder):
            began = mac.clock.now()
            figures, viewed = prepared.played(began)
            took = (mac.clock.now() - began).total_seconds()
            RunFolder.keep(folder, identity, PlayedBy(began, took, commit, config), figures, viewed)
            RunFolder(folder).compare(last, readied.total_seconds() + took)
    return folder


@contextlib.contextmanager
def _kept_only_if_whole(folder: Path) -> Iterator[None]:
    """Removes `folder` if the block raises, so a run that stopped keeps nothing."""
    try:
        yield
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
