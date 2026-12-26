import contextlib
import itertools
from collections.abc import Generator
from dataclasses import dataclass
from pathlib import Path

from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf import HomeShelf
from voicewell.shared.locks import holding, tried, waiting


class Stopped(Exception):
    pass


@dataclass(frozen=True)
class Machine:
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
    def turn(self, whose: str) -> Generator[None, None, None]:
        self.benchmark_folder.mkdir(parents=True, exist_ok=True)
        turn = self.benchmark_folder / "turn-1.lock"
        with contextlib.ExitStack() as held:
            with waiting(lambda: self.clock.now().timestamp()) as waits_for:
                if not held.enter_context(tried(turn)):
                    waits_for(f"{turn.read_text() or 'a run just starting'} to end")
                    held.enter_context(holding(turn))
            turn.write_text(f"the run of {whose}")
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
