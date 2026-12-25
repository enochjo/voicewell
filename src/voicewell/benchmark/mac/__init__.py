import contextlib
import fcntl
import itertools
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf import HomeShelf


class Stopped(Exception):
    pass


@dataclass(frozen=True)
class Mac:
    shelf: HomeShelf
    benchmark_folder: Path
    clock: Clock

    @property
    def test_sets(self) -> Path:
        return self.benchmark_folder / "test-sets"

    @property
    def stored_outputs(self) -> Path:
        return self.benchmark_folder / "stored-model-outputs"

    @property
    def remembered_decoding(self) -> Path:
        return self.benchmark_folder / "remembered-decoding.sqlite"

    @property
    def remembered_replies(self) -> Path:
        return self.benchmark_folder / "remembered-replies.sqlite"

    @property
    def remembered_estimates(self) -> Path:
        return self.benchmark_folder / "remembered-quality-estimates.sqlite"

    @property
    def transcripts(self) -> Path:
        return self.benchmark_folder / "transcripts"

    @property
    def runs(self) -> Path:
        return self.benchmark_folder / "runs"

    @contextlib.contextmanager
    def turn(self, whose: str) -> Iterator[None]:
        self.benchmark_folder.mkdir(parents=True, exist_ok=True)
        with (self.benchmark_folder / "turn-1.lock").open("a+") as turn:
            try:
                fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                turn.seek(0)
                print(f"Waiting for {turn.read() or 'a run just starting'} to end.", flush=True)
                fcntl.flock(turn, fcntl.LOCK_EX)
            turn.truncate(0)
            turn.write(f"the run of {whose}")
            turn.flush()
            yield

    def new_folder(self, within: Path, named: str) -> Path:
        within.mkdir(parents=True, exist_ok=True)
        names = itertools.chain([named], (f"{named}-{number}" for number in itertools.count(2)))
        return next(within / name for name in names if _claimed(within / name))


def _claimed(folder: Path) -> bool:
    try:
        folder.mkdir()
    except FileExistsError:
        return False
    return True
