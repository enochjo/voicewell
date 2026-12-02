"""The test seams and the Phone page's journeys, read from pyproject.toml's [tool.voicewell] tables, the one place they
are listed (ADRs 39, 70). The shape check, the suite and the journeys (scripts/shape.py, suite.py, journeys.py) each read them here."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Seam:
    """One test seam, as pyproject.toml's [[tool.voicewell.test-seams]] lists it."""

    # Its one test file, from the repository's root.
    path: str
    # The program its tests are printed under.
    title: str
    # What its test may import: for a Python seam, Voicewell modules; for the Phone page, its pure piece's path.
    interface: frozenset[str]
    # Test libraries the Phone page's test may import besides its interface; none for a Python seam.
    libraries: frozenset[str]

    @property
    def is_python(self) -> bool:
        return self.path.endswith(".py")


@dataclass(frozen=True)
class Journeys:
    """The Phone page's journey tests, as pyproject.toml's [tool.voicewell.journeys] gives them."""

    # Their folder, playwright.config.ts's testDir.
    folder: str
    title: str
    # Where every step's screenshot is kept, playwright.config.ts's outputDir.
    screenshots: str


def read_seams() -> tuple[list[Seam], Journeys]:
    """The test seams and the journeys, from pyproject.toml, the one place they are listed."""
    with (ROOT / "pyproject.toml").open("rb") as file:
        voicewell = tomllib.load(file)["tool"]["voicewell"]
    seams = [
        Seam(seam["path"], seam["title"], frozenset(seam["interface"]), frozenset(seam.get("libraries", [])))
        for seam in voicewell["test-seams"]
    ]
    listed = voicewell["journeys"]
    return seams, Journeys(listed["folder"], listed["title"], listed["screenshots"])


SEAMS, JOURNEYS = read_seams()
PYTHON_SEAMS = {seam.path: seam for seam in SEAMS if seam.is_python}
# The Phone page's is the one seam Vitest runs; the table listing a second fails here.
(PHONE_PAGE_SEAM,) = [seam for seam in SEAMS if not seam.is_python]
