"""A run of one benchmark: played once, by the working copy and a Config, across the 2×2's Conditions inside one turn of
the Mac, and kept as a run folder, compared with the last run, the last kept whole run of the same part and Translation
direction. Old code is never played. The folder is kept only if whole."""

import contextlib
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from voicewell.benchmark.mac import Mac
from voicewell.benchmark.parts.part import Benchmark
from voicewell.benchmark.run.conditions import prepared
from voicewell.benchmark.run.folder import PlayedBy, RunFolder
from voicewell.benchmark.run.played import PlayedConfig, PlayedOn
from voicewell.benchmark.test_set import KeptTestSets

__all__ = ["PlayedConfig", "PlayedOn", "RunFolder", "play"]


def play(
    mac: Mac, test_sets: KeptTestSets, benchmark: Benchmark[Any], code: PlayedOn, config: PlayedConfig
) -> RunFolder:
    """Plays `benchmark` by its working copy, at `code`, and `config`, compares it with the last run, and gives its folder.
    Raises Stopped, keeping nothing, when it can't play."""
    # The run's own time runs from here to its comparison, but for waiting its turn.
    started = mac.clock.now()
    ready = prepared(mac, test_sets, benchmark, config.config)
    print(ready.expected(), flush=True)
    readied = mac.clock.now() - started
    identity = benchmark.metrics.identity
    name = f"{started:%Y-%m-%d-%H%M}-{identity.name}"
    with mac.turn(name):
        # Found inside the turn, so a run kept by another checkout meanwhile is the last run.
        last = RunFolder.last(mac.runs, identity)
        folder = RunFolder(mac.new_folder(mac.runs, name))
        with _kept_only_if_whole(folder.path):
            began = mac.clock.now()
            figures, viewer_file = ready.played()
            took = (mac.clock.now() - began).total_seconds()
            folder.keep(identity, PlayedBy(began, took, code, config), figures, viewer_file)
            folder.compare(last, readied.total_seconds() + took)
    return folder


@contextlib.contextmanager
def _kept_only_if_whole(folder: Path) -> Iterator[None]:
    """Removes `folder` if the block raises, so a run that stopped keeps nothing."""
    try:
        yield
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
