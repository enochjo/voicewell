"""The checkout the tooling works on: where it is, the files git keeps in it, and which of them are tests or shell
scripts. Each file is named by its path from the root."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# A seam's one test file, as its test runner finds it beside its program: test_<program>.py for pytest, or
# <program>.test.ts for Vitest, whose vitest.config.ts includes the same.
SEAM_TEST = re.compile(r"(^|/)(test_[^/]*\.py|[^/]*\.test\.ts)$")
_RUN_BY_A_SHELL = re.compile(rb"^#!.*[/ ](ba)?sh(\s|$)")


def kept_files() -> list[str]:
    """Every file git would keep, committed, staged or new, but not ignored, sorted."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    # A kept file deleted but not yet committed is still listed.
    return sorted(path for path in set(listed.split("\0")) if path and (ROOT / path).is_file())


def is_shell_script(path: str) -> bool:
    """Whether the kept file `path` is a shell script, by its ending or, as most have none, its first line."""
    if path.endswith(".sh"):
        return True
    with (ROOT / path).open("rb") as file:
        return _RUN_BY_A_SHELL.match(file.readline()) is not None
