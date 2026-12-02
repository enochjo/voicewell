"""The Surroundings port's one fake, for the Bench's tests (ADRs 39, 70)."""

import contextlib
import pickle
import shutil
import sys
from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying import PlayedInCheckout, Recipe, Side, SideHere
from voicewell.bench.replaying.side_playing.fake import FakeSide

# The file in a checkout holding the side its `bench-side` plays and its recipes, as `_BENCH_SIDE_HANDED_ITS_SIDE`
# reads them.
_ITS_SIDE = "its side.pickle"
# A checkout's `bench-side` in a test: its own code, from its own `src`, answers as the side handed to it, opening the
# Test clip set against the recipes handed to it, its copy in the checkout's own folder, and refuses to answer if its
# code came from anywhere else.
_BENCH_SIDE_HANDED_ITS_SIDE = """
import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path("src").resolve()))
from voicewell.bench.replaying import bench_side

if not Path(sys.modules[bench_side.__module__].__file__).is_relative_to(Path.cwd()):
    sys.exit("This side was played by code outside its checkout")
handed, *arguments = sys.argv[1:]
side, scenarios = pickle.loads(Path(handed).read_bytes())
bench_side(side, scenarios, Path("test-clip-sets"), arguments)
"""
_BENCH_SIDE = (sys.executable, "-c", _BENCH_SIDE_HANDED_ITS_SIDE, _ITS_SIDE)


@dataclass(frozen=True)
class Commit:
    """A commit's code, in the checkout `code`, named `commit` in what its side says it played with, its side played in
    the test's process, finding the Recorded hearings on `shelf` that a Listener whose models are at `builds` would
    make, and answering lacking the measures named in `lacking`, as code that doesn't have them yet would (ADR 75)."""

    code: Path
    commit: str
    shelf: HomeShelf
    builds: tuple[str, ...]
    lacking: Collection[str] = ()


@dataclass(frozen=True)
class CheckedOut:
    """Main's latest commit, its code copied from `code` into a checkout of its own in the folder `checkouts`, removed
    once played, named `commit` in what its side says it played with, its side played for real by that checkout's own
    `bench-side` in a process of its own, finding the Recorded hearings on `shelf` that a Listener whose models are at
    `builds` would make, opening the Test clip set against `recipes`."""

    code: Path
    commit: str
    shelf: HomeShelf
    builds: tuple[str, ...]
    recipes: Sequence[Recipe]
    checkouts: Path


class FakeSurroundings:
    """Where a test's Bench run starts: in `here`'s checkout, on `branch`, while `open_branches` are open on GitHub,
    with main's latest commit `mains_latest`, None when the run never asks for it, as on main. `owner` answers whether
    the owner typed yes to each question put to them; by default no one is at the keyboard to."""

    def __init__(
        self,
        branch: str,
        here: Commit,
        open_branches: Collection[str],
        mains_latest: Commit | CheckedOut | None = None,
        owner: Callable[[str], bool] = lambda question: False,
    ) -> None:
        self.branch = branch
        self._here = here
        self._open_branches = open_branches
        self._mains_latest = mains_latest
        self._owner = owner

    def this_runs_side(self) -> Side:
        return _played_here(self.branch, self._here)

    @contextlib.contextmanager
    def mains_latest(self) -> Iterator[Side]:
        mains = self._mains_latest
        # A run on main never asks for main's latest commit.
        assert mains is not None
        if isinstance(mains, Commit):
            yield _played_here("main", mains)
            return
        folder = mains.checkouts / "main"
        folder.mkdir(parents=True)
        for name in ("pyproject.toml", "uv.lock"):
            shutil.copy(mains.code / name, folder / name)
        shutil.copytree(mains.code / "src", folder / "src", ignore=shutil.ignore_patterns("__pycache__"))
        try:
            side = SideHere("this checkout", mains.commit, mains.shelf, mains.builds)
            (folder / _ITS_SIDE).write_bytes(pickle.dumps((side, mains.recipes)))
            yield PlayedInCheckout("main", folder, _BENCH_SIDE)
        finally:
            shutil.rmtree(folder)

    def open_branches(self) -> Collection[str]:
        return self._open_branches

    def owner_types_yes(self, question: str) -> bool:
        return self._owner(question)


def _played_here(name: str, commit: Commit) -> FakeSide:
    """The side named `name` of `commit`, played in the test's process as `commit` says."""
    return FakeSide(name, commit.commit, commit.shelf, commit.builds, commit.code, commit.lacking)
