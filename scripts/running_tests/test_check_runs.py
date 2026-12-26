import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from checkout import ROOT

_NOT_RUN = 2

_FAILS_ONCE = """
from pathlib import Path

def test_it_fails_once():
    been = Path({been!r})
    if not been.exists():
        been.touch()
        raise RuntimeError("the wind blew")
"""

_CANT_RUN = """
import pytest
from results import COULDNT_RUN

def test_it_needs_what_is_not_there():
    pytest.exit("no iPhone", returncode=COULDNT_RUN)
"""

_PASSES = "def test_it_passes():\n    pass\n"

_FAILS = "def test_it_fails():\n    assert 1 == 2\n"

_RUNS_ANOTHER = """
import os
import subprocess
import sys

def test_another_run():
    alone = {{name: value for name, value in os.environ.items() if name != "VOICEWELL_RUN"}} | {settings}
    command = [sys.executable, "scripts/running_tests/check_runs.py", "tests", *{files}]
    assert subprocess.run(command, cwd={top!r}, env=alone, check=False).returncode == {status}
"""


_LOADS_ONCE_IT_HAS_FAILED = """
from pathlib import Path

if not Path("BEEN").exists():
    Path("BEEN").touch()
    raise RuntimeError("the wind blew")

def test_it():
    pass
"""

_STICKS_ONCE = """
import time
from pathlib import Path

def test_it_sticks_once():
    if not Path("BEEN").exists():
        Path("BEEN").touch()
        time.sleep(60)
"""

_IN_VITEST = """
import { existsSync, writeFileSync } from "node:fs";
import { beforeAll, describe, test } from "vitest";

const failsOnce = () => {
  if (!existsSync("BEEN")) {
    writeFileSync("BEEN", "");
    throw new Error("the wind blew");
  }
};
"""
_SETS_UP_ONCE_IT_HAS_FAILED = f"{_IN_VITEST}beforeAll(failsOnce);\ntest('it', () => {{}});\n"
_SETS_UP_A_GROUP_ONCE_IT_HAS_FAILED = (
    f"{_IN_VITEST}describe('group', () => {{ beforeAll(failsOnce); test('it', () => {{}}); }});\n"
)
_LOADS_IN_VITEST_ONCE_IT_HAS_FAILED = f"{_IN_VITEST}failsOnce();\ntest('it', () => {{}});\n"
_LEAVES_AN_ERROR_BEHIND_ONCE = (
    f"{_IN_VITEST}test('it', async () => {{ setTimeout(failsOnce); await new Promise((r) => setTimeout(r, 50)); }});\n"
)


@dataclass(frozen=True)
class _Ran:
    status: int
    said: str


class Checkout:
    def __init__(self, top: Path) -> None:
        self._top = top
        shutil.copytree(
            ROOT / "scripts/running_tests",
            top / "scripts/running_tests",
            ignore=shutil.ignore_patterns("test_*", "__pycache__"),
        )
        for file in ("pyproject.toml", ".gitignore", "vitest.config.ts", "package.json"):
            shutil.copy2(ROOT / file, top)
        (top / "node_modules").symlink_to(ROOT / "node_modules")
        self._runner_has("_ON_A_MAC = False\n", instead_of='_ON_A_MAC = sys.platform == "darwin"\n')
        self._git("init", "--quiet")
        self._git("add", "pyproject.toml")

    def holds(self, file: str, *, body: str) -> None:
        (self._top / file).parent.mkdir(parents=True, exist_ok=True)
        (self._top / file).write_text(body)

    def stops_the_stuck_after(self, *, seconds: int) -> None:
        self._runner_has(f"_HANG_STOP_SECONDS = {seconds}\n", instead_of="_HANG_STOP_SECONDS = 10 * 60\n")

    def shares_a_mac_with_those_in(self, folder: Path) -> None:
        self._runner_has("_ON_A_MAC = True\n", instead_of="_ON_A_MAC = False\n")
        self._runner_has(
            f"_MACHINE_LEDGER = Path({str(folder / 'ledger')!r})\n",
            instead_of='_MACHINE_LEDGER = Path("/tmp/voicewell-memory-budget")\n',
            within="memory_budget.py",
        )

    def tested(self, *files: str) -> _Ran:
        return self._ran(["tests", *files], on_github="false")

    def tested_from_a_test(self, *files: str, status: int, **settings: str) -> str:
        return _RUNS_ANOTHER.format(top=str(self._top), files=files, status=status, settings=settings)

    def all_tested(self, *, on_github: str) -> _Ran:
        return self._ran(["all"], on_github=on_github)

    def _ran(self, asked: Sequence[str], *, on_github: str) -> _Ran:
        alone = {name: value for name, value in os.environ.items() if not name.startswith("VOICEWELL_")}
        alone["GITHUB_ACTIONS"] = on_github
        command = [sys.executable, "scripts/running_tests/check_runs.py", *asked]
        ran = subprocess.run(command, cwd=self._top, env=alone, capture_output=True, text=True, check=False)
        return _Ran(ran.returncode, ran.stdout + ran.stderr)

    def _runner_has(self, line: str, *, instead_of: str, within: str = "check_runs.py") -> None:
        runner = self._top / "scripts/running_tests" / within
        body = runner.read_text()
        assert body.count(instead_of) == 1
        runner.write_text(body.replace(instead_of, line))

    def _git(self, *words: str) -> None:
        subprocess.run(["git", *words], cwd=self._top, check=True)


@pytest.fixture
def checkout(tmp_path: Path) -> Checkout:
    return Checkout(tmp_path / "checkout")


def test_a_test_that_fails_then_passes_on_the_same_code_is_called_unreliable(
    checkout: Checkout, tmp_path: Path
) -> None:
    been = tmp_path / "been"
    checkout.holds("test_one.py", body=_FAILS_ONCE.format(been=str(been)))

    failed = checkout.tested("test_one.py")
    passed = checkout.tested("test_one.py")
    assert (failed.status, passed.status) == (1, 0)
    (unreliable,) = [line for line in passed.said.splitlines() if line.startswith("UNRELIABLE")]
    assert "test_it_fails_once" in unreliable
    assert "the wind blew" in unreliable


@pytest.mark.parametrize(
    ("file", "body"),
    [
        ("test_one.py", _LOADS_ONCE_IT_HAS_FAILED),
        ("one.test.ts", _SETS_UP_ONCE_IT_HAS_FAILED),
        ("one.test.ts", _SETS_UP_A_GROUP_ONCE_IT_HAS_FAILED),
        ("one.test.ts", _LOADS_IN_VITEST_ONCE_IT_HAS_FAILED),
        ("one.test.ts", _LEAVES_AN_ERROR_BEHIND_ONCE),
    ],
    ids=["a file that can't load", "set-up", "a group's set-up", "a Phone page file that can't load", "a stray error"],
)
def test_a_failure_outside_any_test_is_called_unreliable_too(
    checkout: Checkout, tmp_path: Path, *, file: str, body: str
) -> None:
    checkout.holds(file, body=body.replace("BEEN", str(tmp_path / "been")))

    failed = checkout.tested(file)
    passed = checkout.tested(file)
    assert (failed.status, passed.status) == (1, 0), passed.said
    (unreliable,) = [line for line in passed.said.splitlines() if line.startswith("UNRELIABLE")]
    assert "the wind blew" in unreliable


def test_a_run_stopped_as_stuck_is_called_unreliable_once_it_ends(checkout: Checkout, tmp_path: Path) -> None:
    checkout.stops_the_stuck_after(seconds=3)
    checkout.holds("test_one.py", body=_STICKS_ONCE.replace("BEEN", str(tmp_path / "been")))

    failed = checkout.tested("test_one.py")
    passed = checkout.tested("test_one.py")
    assert (failed.status, passed.status) == (1, 0), passed.said
    assert len([line for line in passed.said.splitlines() if line.startswith("UNRELIABLE")]) == 1


def test_a_test_that_passes_once_its_code_is_mended_is_not(checkout: Checkout) -> None:
    checkout.holds("test_one.py", body=_FAILS)
    failed = checkout.tested("test_one.py")
    checkout.holds("test_one.py", body=_FAILS.replace("2", "1"))
    passed = checkout.tested("test_one.py")

    assert (failed.status, passed.status) == (1, 0)
    assert "UNRELIABLE" not in passed.said


def test_what_could_not_run_neither_passes_nor_fails_and_hides_no_failure(checkout: Checkout) -> None:
    checkout.holds("test_one.py", body=_CANT_RUN)
    checkout.holds("test_two.py", body=_FAILS)

    assert checkout.tested("test_one.py").status == _NOT_RUN
    assert checkout.tested("test_one.py", "test_two.py").status == 1
    checkout.holds("test_one.py", body=_FAILS + _CANT_RUN)
    assert checkout.tested("test_one.py").status == 1


def test_a_second_run_from_one_checkout_is_refused_not_failed(checkout: Checkout) -> None:
    checkout.holds("test_one.py", body=checkout.tested_from_a_test("test_other.py", status=2))
    checkout.holds("test_other.py", body=_FAILS)

    ran = checkout.tested("test_one.py")
    assert ran.status == 0, ran.said


def test_only_github_runs_all_the_tests(checkout: Checkout) -> None:
    checkout.holds("test_one.py", body=_FAILS)

    assert checkout.all_tested(on_github="false").status == _NOT_RUN
    assert checkout.all_tested(on_github="true").status == 1


def test_a_mac_with_two_other_checkouts_busy_runs_only_what_needs_the_simulated_iphone_unless_told_to(
    tmp_path: Path,
) -> None:
    on_the_iphone = "src/voicewell/test_faked_voicewell.py"
    first, second, third = (Checkout(tmp_path / name) for name in ("first", "second", "third"))
    for checkout in (first, second, third):
        checkout.shares_a_mac_with_those_in(tmp_path)
    third.holds("test_one.py", body=_PASSES)
    third.holds(on_the_iphone, body=_PASSES)
    second.holds("test_refused.py", body=third.tested_from_a_test("test_one.py", status=2))
    second.holds("test_iphone.py", body=third.tested_from_a_test(on_the_iphone, status=0))
    second.holds("test_kept.py", body=third.tested_from_a_test("test_one.py", status=0, VOICEWELL_TESTS_HERE="1"))
    first.holds("test_one_busy.py", body=third.tested_from_a_test("test_one.py", status=0))
    in_second = ("test_refused.py", "test_iphone.py", "test_kept.py")
    first.holds("test_two_busy.py", body=second.tested_from_a_test(*in_second, status=0))

    assert third.tested("test_one.py").status == 0
    ran = first.tested("test_one_busy.py", "test_two_busy.py")
    assert ran.status == 0, ran.said


def test_vitest_refuses_a_run_that_did_not_come_through_the_runner() -> None:
    alone = {name: value for name, value in os.environ.items() if name != "VOICEWELL_RUN"}
    command = [str(ROOT / "node_modules/.bin/vitest"), "run", "account"]
    ran = subprocess.run(command, cwd=ROOT, env=alone, capture_output=True, text=True, check=False)

    assert ran.returncode == _NOT_RUN
