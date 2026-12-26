import contextlib
import shutil
from collections.abc import Iterator
from pathlib import Path

from voicewell.benchmark.machine import Machine
from voicewell.benchmark.parts.part import Benchmark, Figures
from voicewell.benchmark.run.conditions import prepared
from voicewell.benchmark.run.folder import PlayedBy, RunFolder
from voicewell.benchmark.run.played import PlayedConfig, PlayedOn
from voicewell.benchmark.test_set import KeptTestSets

__all__ = ["PlayedConfig", "PlayedOn", "RunFolder", "play"]


def play[Unfinished, F: Figures](
    machine: Machine,
    test_sets: KeptTestSets,
    benchmark: Benchmark[Unfinished, F],
    code: PlayedOn,
    config: PlayedConfig,
) -> RunFolder:
    started = machine.clock.now()
    ready = prepared(machine, test_sets, benchmark, config.config)
    print(ready.expected(), flush=True)
    readied = machine.clock.now() - started
    identity = benchmark.metrics.identity
    name = f"{started:%Y-%m-%d-%H%M}-{identity.name}"
    with machine.turn(name):
        last = RunFolder.last(machine.runs, identity)
        folder = RunFolder(machine.new_folder(machine.runs, name))
        with _kept_only_if_whole(folder.path):
            began = machine.clock.now()
            played = ready.played()
            took = (machine.clock.now() - began).total_seconds()
            folder.keep(identity, PlayedBy(began, took, code, config), played.results, played.viewer_file)
            folder.compare(last, readied.total_seconds() + took, played.said)
    return folder


@contextlib.contextmanager
def _kept_only_if_whole(folder: Path) -> Iterator[None]:
    try:
        yield
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
