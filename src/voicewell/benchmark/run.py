"""A run of one benchmark: played once, by the working copy, across the 2×2's Conditions inside one turn of the Mac, and
kept as a run folder holding what it played and its comparison with the last run, the last kept whole run of the same
part and Translation direction. Old code is never played. The folder is kept only if whole."""

import contextlib
import json
import shutil
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voicewell.benchmark.comparison import RESULTS, compared_with, last_run
from voicewell.benchmark.conditions import Conditions, PlayedRun
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.part import Benchmark


@dataclass(frozen=True)
class PlayedOn:
    """The code a run played: the commit its working copy was at, and whether it held unsaved changes besides."""

    commit: str
    unsaved_changes: bool


def play(mac: Mac, conditions: Conditions, benchmark: Benchmark[Any], commit: PlayedOn) -> Path:
    """Plays `benchmark` in `conditions` by its working copy at `commit`, compares it with the last run, and returns
    its run folder. Raises Stopped, keeping nothing, in one sentence, when it can't play."""
    # The run's own time runs from here to its comparison, but for waiting its turn.
    started = mac.clock.now()
    expected = conditions.prepared(mac, benchmark)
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
            played = conditions.played(mac, benchmark, began)
            took = (mac.clock.now() - began).total_seconds()
            # What a run's results keep of what it played: its part, any direction, and its Source language.
            results = identity.kept() | {"languages": benchmark.source}
            _kept(folder, played, results | {"started_at": began.isoformat(), "took_seconds": took}, commit)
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
