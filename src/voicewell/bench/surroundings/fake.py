"""The Surroundings port's one fake, for the Bench's tests (ADRs 39, 70)."""

import contextlib
import pickle
import shutil
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench.replaying import Recipe, SideHere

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


@dataclass(frozen=True)
class Commit:
    """A commit's code, in the checkout `code`, the side its `bench-side` plays, `side`, and its recipes,
    `scenarios`."""

    code: Path
    side: SideHere
    scenarios: Sequence[Recipe]


class FakeSurroundings:
    """Where a test's Bench run starts: in `here`'s checkout, on `branch`, while `open_branches` are open on GitHub,
    with main's latest commit `mains_latest`, None when the run never asks for it, as on main. Each checkout of main's
    latest commit is made in the folder `checkouts`, copied from its code, and removed once used. Each side is played
    by its own checkout's `bench-side`, its code that checkout's, answering as its commit's side. No one is at the
    keyboard to type yes; `asked` holds every question put to the owner."""

    def __init__(
        self, branch: str, here: Commit, open_branches: Sequence[str], mains_latest: Commit | None, checkouts: Path
    ) -> None:
        self.checkout = _handed(here.code, here)
        self.branch = branch
        self.bench_side = (sys.executable, "-c", _BENCH_SIDE_HANDED_ITS_SIDE, _ITS_SIDE)
        self.builds = here.side.builds
        self.asked: list[str] = []
        self._open_branches = open_branches
        self._mains_latest = mains_latest
        self._checkouts = checkouts

    def open_branches(self) -> Sequence[str]:
        return self._open_branches

    @contextlib.contextmanager
    def mains_latest_commit(self) -> Iterator[Path]:
        mains = self._mains_latest
        # A run on main never asks for main's latest commit.
        assert mains is not None
        folder = self._checkouts / "main"
        folder.mkdir(parents=True)
        for name in ("pyproject.toml", "uv.lock"):
            shutil.copy(mains.code / name, folder / name)
        shutil.copytree(mains.code / "src", folder / "src", ignore=shutil.ignore_patterns("__pycache__"))
        try:
            yield _handed(folder, mains)
        finally:
            shutil.rmtree(folder)

    def owner_types_yes(self, question: str) -> bool:
        self.asked.append(question)
        return False


def _handed(checkout: Path, commit: Commit) -> Path:
    """`checkout`, its `bench-side` handed `commit`'s side to play and its recipes."""
    (checkout / _ITS_SIDE).write_bytes(pickle.dumps((commit.side, commit.scenarios)))
    return checkout
