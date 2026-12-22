"""What the tooling reads from the project settings file, and how it finds a seam's tests. Read on import; a missing or
misshapen table stops the check that imported it."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# A seam's one test file, by its path from the root, as its test runner finds it beside its program: test_<program>.py
# for pytest, or <program>.test.ts for Vitest, whose vitest.config.ts includes the same.
SEAM_TEST = re.compile(r"(^|/)(test_[^/]*\.py|[^/]*\.test\.ts)$")

# Where the Harness leaves the Drawing, from the root.
SHOTS = Path("phone_page/shots")

with (ROOT / "pyproject.toml").open("rb") as _file:
    _SETTINGS = tomllib.load(_file)["tool"]

# What test runs on the Mac may hold of its memory at once, and what a WebKit browser and each page it opens hold, in
# MB, by name: "budget", "webkit-browser", "webkit-page" (scripts/memory_budget.py).
MEMORY_MB_OF: dict[str, int] = {
    name.removesuffix("-mb"): size for name, size in _SETTINGS["voicewell"]["memory"].items()
}

# The contract naming the modules only the session tests and the Benchmark play Phones with.
KEPT_OUT_OF_THE_IMAGE = "No deployed program loads the Played table"
# Those modules, as the contract names them, such as "voicewell.played_table".
MODULES_KEPT_OUT_OF_THE_IMAGE: list[str] = next(
    contract["forbidden_modules"]
    for contract in _SETTINGS["importlinter"]["contracts"]
    if contract["name"] == KEPT_OUT_OF_THE_IMAGE
)
