import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from checkout import ROOT

_NOT_RUN = 2

_CANT_RUN = """
import pytest
from results import COULDNT_RUN

def test_it_needs_what_is_not_there():
    pytest.exit("no iPhone", returncode=COULDNT_RUN)
"""

_FAILS = "def test_it_fails():\n    assert 1 == 2\n"


class Checkout:
    def __init__(self, top: Path) -> None:
        self._top = top
        for folder in ("scripts/running_tests", "lint", "src/voicewell/shared"):
            shutil.copytree(ROOT / folder, top / folder, ignore=shutil.ignore_patterns("test_*", "__pycache__"))
        shutil.copy2(ROOT / "src/voicewell/__init__.py", top / "src/voicewell")
        for file in ("pyproject.toml", ".gitignore"):
            shutil.copy2(ROOT / file, top)
        self._git("init", "--quiet")
        self._git("add", "pyproject.toml")

    def holds(self, file: str, *, body: str) -> None:
        (self._top / file).write_text(body)

    def status_of_testing(self, *files: str) -> int:
        alone = {name: value for name, value in os.environ.items() if not name.startswith("VOICEWELL_")}
        command = [sys.executable, "scripts/running_tests/check_runs.py", "tests", *files]
        settings = {**alone, "PYTHONPATH": str(self._top / "src")}
        return subprocess.run(command, cwd=self._top, env=settings, check=False).returncode

    def _git(self, *words: str) -> None:
        subprocess.run(["git", *words], cwd=self._top, check=True)


@pytest.fixture
def checkout(tmp_path: Path) -> Checkout:
    return Checkout(tmp_path / "checkout")


def test_what_could_not_run_neither_passes_nor_fails_and_hides_no_failure(checkout: Checkout) -> None:
    checkout.holds("test_one.py", body=_CANT_RUN)
    checkout.holds("test_two.py", body=_FAILS)

    assert checkout.status_of_testing("test_one.py") == _NOT_RUN
    assert checkout.status_of_testing("test_one.py", "test_two.py") == 1
    checkout.holds("test_one.py", body=_FAILS + _CANT_RUN)
    assert checkout.status_of_testing("test_one.py") == 1
