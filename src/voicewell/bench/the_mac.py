"""The Mac a Bench command runs on, as one value: what of the machine a Bench run, a Quick look or the Install trial
uses."""

from dataclasses import dataclass
from pathlib import Path

from voicewell.bench.home_shelf import HomeShelf
from voicewell.clock import Clock


@dataclass(frozen=True)
class Mac:
    """The Mac a Bench command runs on: the Home shelf `shelf` it reaches; its Bench folder `bench_folder`, shared by
    every checkout on it, where runs keep their Reports and take turns and Install trials keep their logs; the folder
    `local_copies` of its copies of Test clip sets; and its `clock`."""

    shelf: HomeShelf
    bench_folder: Path
    local_copies: Path
    clock: Clock
