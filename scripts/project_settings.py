"""What the checks read from pyproject.toml, the project settings file, which is parsed here and nowhere else: the test
seams (ADRs 39, 70, 86) and the modules kept out of the Front desk's image. Read once, on import; a table missing or
misshapen stops the check that imported it.
"""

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


with (ROOT / "pyproject.toml").open("rb") as _file:
    _SETTINGS = tomllib.load(_file)["tool"]
_VOICEWELL = _SETTINGS["voicewell"]

SEAMS = [
    Seam(seam["path"], seam["title"], frozenset(seam["interface"]), frozenset(seam.get("libraries", [])))
    for seam in _VOICEWELL["test-seams"]
]
PYTHON_SEAMS = {seam.path: seam for seam in SEAMS if seam.is_python}
# The Phone page's is the one seam Vitest runs; the table listing a second fails here.
(PHONE_PAGE_SEAM,) = [seam for seam in SEAMS if not seam.is_python]

# The import-linter contract naming the modules only the session tests and the Bench play Phones with.
KEPT_OUT_OF_THE_IMAGE = "No deployed program loads the Stand-in Phone or Playing a table"
# Those modules, as the contract names them, such as "voicewell.phone_link.stand_in_phone".
MODULES_KEPT_OUT_OF_THE_IMAGE: list[str] = next(
    contract["forbidden_modules"]
    for contract in _SETTINGS["importlinter"]["contracts"]
    if contract["name"] == KEPT_OUT_OF_THE_IMAGE
)
