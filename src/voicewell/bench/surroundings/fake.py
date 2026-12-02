"""The Surroundings port's one fake, for the Bench's tests (ADR 150)."""

import contextlib
import pickle
import shutil
import sys
from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying import CHECKOUT, PlayedInCheckout, Recipe, Side, SideHere
from voicewell.bench.replaying.sides.fake import FakeSide

# The models' builds a side's Listener is at unless a test stands in for others, as the Listener's fake is given them.
BUILDS = ("speech model 1", "diarizer 1")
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
    """A commit's code, in the checkout `code`, by default the one this code runs from, its side played in the test's
    process, finding the Recorded hearings that a Listener whose models are at `builds` would make on `shelf`, by
    default the run's, and answering lacking the measures named in `lacking`, as code that doesn't have them yet would
    (ADR 142)."""

    builds: tuple[str, ...] = BUILDS
    code: Path = CHECKOUT
    lacking: Collection[str] = ()
    shelf: HomeShelf | None = None


@dataclass(frozen=True)
class CheckedOut:
    """Main's latest commit, its code copied from `code`, by default the checkout this code runs from, into a checkout
    of its own in the folder `checkouts`, removed once played, its side played for real by that checkout's own
    `bench-side` in a process of its own, finding the Recorded hearings on the run's Home shelf that a Listener whose
    models are at `builds` would make, opening the Test clip set against `recipes`."""

    recipes: Sequence[Recipe]
    checkouts: Path
    code: Path = CHECKOUT
    builds: tuple[str, ...] = BUILDS


class FakeSurroundings:
    """Where a test's Bench run starts, its sides finding their Recorded hearings on the Home shelf `shelf`: on
    `branch`, by default main, while `open_branches` are open on GitHub, by default main and `branch`. This run's side
    is `here`, by default this checkout's code, and main's latest commit is `main`, by default this checkout's code
    too, each played in the test's process; each side's commit is named for its side, as "main's commit", and main has
    gained the commits titled `main_gained`, newest first, since main's commit, none by default; this run's checkout
    holds main's latest commit unless `holds_mains_latest` says not, as when it has commits or edits main on GitHub
    doesn't. `owner` answers
    whether the owner typed yes to each question put to them; by default no one is at the keyboard to."""

    def __init__(
        self,
        shelf: HomeShelf,
        branch: str = "main",
        here: Commit = Commit(),
        main: Commit | CheckedOut = Commit(),
        open_branches: Collection[str] | None = None,
        owner: Callable[[str], bool] = lambda question: False,
        main_gained: Sequence[str] = (),
        holds_mains_latest: bool = True,
    ) -> None:
        self.branch = branch
        self._shelf = shelf
        self._here = here
        self._main = main
        self._open_branches = sorted({"main", branch}) if open_branches is None else open_branches
        self._owner = owner
        self._main_gained = main_gained
        self._holds_mains_latest = holds_mains_latest

    def this_runs_side(self) -> Side:
        return self._played_here(self.branch, self._here)

    @contextlib.contextmanager
    def mains_latest(self) -> Iterator[Side]:
        # A run on main never asks for main's latest commit.
        assert self.branch != "main"
        mains = self._main
        if isinstance(mains, Commit):
            yield self._played_here("main", mains)
            return
        folder = mains.checkouts / "main"
        folder.mkdir(parents=True)
        for name in ("pyproject.toml", "uv.lock"):
            shutil.copy(mains.code / name, folder / name)
        shutil.copytree(mains.code / "src", folder / "src", ignore=shutil.ignore_patterns("__pycache__"))
        try:
            side = SideHere("this checkout", _commit_named("main"), self._shelf, mains.builds)
            (folder / _ITS_SIDE).write_bytes(pickle.dumps((side, mains.recipes)))
            yield PlayedInCheckout("main", folder, _BENCH_SIDE)
        finally:
            shutil.rmtree(folder)

    def mains_commits_since(self, commit: str) -> Sequence[str] | None:
        # Main's history holds main's commit alone.
        return self._main_gained if commit == _commit_named("main") else None

    def holds_mains_latest(self) -> bool:
        return self._holds_mains_latest

    def open_branches(self) -> Collection[str]:
        return self._open_branches

    def owner_types_yes(self, question: str) -> bool:
        return self._owner(question)

    def _played_here(self, name: str, commit: Commit) -> FakeSide:
        """The side named `name` of `commit`, played in the test's process as `commit` says."""
        shelf = self._shelf if commit.shelf is None else commit.shelf
        return FakeSide(name, _commit_named(name), shelf, commit.builds, commit.code, commit.lacking)


def _commit_named(side: str) -> str:
    """The name of the commit the side named `side` plays, as what it played with says it."""
    return f"{side}'s commit"
