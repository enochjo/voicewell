import contextlib
import shutil
from collections.abc import Generator
from pathlib import Path

from voicewell.benchmark.machine import Machine
from voicewell.benchmark.parts.part import Benchmark, Figures
from voicewell.benchmark.run.conditions import prepared
from voicewell.benchmark.run.folder import RunFolder
from voicewell.benchmark.run.played import PlayedConfig, PlayedOn
from voicewell.benchmark.run.results import RunResults
from voicewell.benchmark.test_set import KeptTestSets

__all__ = ["PlayedConfig", "PlayedOn", "RunFolder", "play"]


def play[Unfinished, F: Figures](
    machine: Machine,
    test_sets: KeptTestSets,
    benchmark: Benchmark[Unfinished, F],
    *,
    code: PlayedOn,
    config: PlayedConfig,
) -> RunFolder:
    started = machine.clock.now()
    ready = prepared(machine, test_sets, benchmark, config=config.config)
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
            results = RunResults(identity, config.name, config.shipped, began, took, code, played.conditions)
            folder.keep(results, config.text, played, last=last, took_seconds=readied.total_seconds() + took)
    return folder


@contextlib.contextmanager
def _kept_only_if_whole(folder: Path) -> Generator[None, None, None]:
    try:
        yield
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
