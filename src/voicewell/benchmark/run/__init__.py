import contextlib
import shutil
from collections.abc import Iterator
from pathlib import Path

from voicewell.benchmark.mac import Mac
from voicewell.benchmark.parts.part import Benchmark, Figures
from voicewell.benchmark.run.conditions import prepared
from voicewell.benchmark.run.folder import PlayedBy, RunFolder
from voicewell.benchmark.run.played import PlayedConfig, PlayedOn
from voicewell.benchmark.test_set import KeptTestSets

__all__ = ["PlayedConfig", "PlayedOn", "RunFolder", "play"]


def play[F: Figures](
    mac: Mac, test_sets: KeptTestSets, benchmark: Benchmark[F], code: PlayedOn, config: PlayedConfig
) -> RunFolder:
    started = mac.clock.now()
    ready = prepared(mac, test_sets, benchmark, config.config)
    print(ready.expected(), flush=True)
    readied = mac.clock.now() - started
    identity = benchmark.metrics.identity
    name = f"{started:%Y-%m-%d-%H%M}-{identity.name}"
    with mac.turn(name):
        last = RunFolder.last(mac.runs, identity)
        folder = RunFolder(mac.new_folder(mac.runs, name))
        with _kept_only_if_whole(folder.path):
            began = mac.clock.now()
            played = ready.played()
            took = (mac.clock.now() - began).total_seconds()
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
