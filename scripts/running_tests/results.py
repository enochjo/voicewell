import csv
import os
import shutil
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import astuple, dataclass, fields
from pathlib import Path

from checkout import ROOT

from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.wire import read_answer, read_by_name, written

COULDNT_RUN = 75
RESULTS_SETTING = "VOICEWELL_TEST_RESULTS"

_FAILED, _PASSED_AFTER = "failed", "passed on the code it failed on"


@dataclass(frozen=True)
class _Row:
    at: str
    checkout: str
    code: str
    test: str
    outcome: str
    why: str


@dataclass(frozen=True)
class Outcome:
    test: str
    why: str | None


def told(test: str, *, why_failed: str | None) -> None:
    with Path(os.environ[RESULTS_SETTING]).open("a", encoding="utf-8") as file:
        file.write(written(Outcome(test, why_failed)) + "\n")


def read(path: Path) -> list[Outcome]:
    results: dict[str, Outcome] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        one = read_answer(line, Outcome)
        if one.test not in results or one.why is not None:
            results[one.test] = one
    return list(results.values())


def code_now() -> str:
    with tempfile.TemporaryDirectory() as folder:
        index = Path(folder) / "index"
        shutil.copy2(_git("rev-parse", "--path-format=absolute", "--git-path", "index", index=None), index)
        _git("add", "--all", index=index)
        return _git("write-tree", index=index)


def keep_and_find_unreliable(results: Sequence[Outcome], code: str) -> list[str]:
    log = (
        Path(_git("rev-parse", "--path-format=absolute", "--git-common-dir", index=None)) / "voicewell-test-results.tsv"
    )
    failed_before = _failures_on(code, log)
    at = SystemClock().now().astimezone().isoformat(timespec="seconds")
    rows, unreliable = list[_Row](), list[str]()

    def row(one: Outcome, outcome: str, *, why: str) -> _Row:
        return _Row(at, checkout=str(ROOT), code=code, test=one.test, outcome=outcome, why=why)

    for one in results:
        if one.why is not None:
            rows.append(row(one, _FAILED, why=one.why))
        elif before := failed_before.get(one.test):
            rows.append(row(one, _PASSED_AFTER, why=before.why))
            unreliable.append(
                f"UNRELIABLE  {one.test} passed, but failed on this same code at {before.at}: {before.why}"
            )
    if rows:
        new = not log.exists()
        with log.open("a", newline="") as file:
            csv.writer(file, delimiter="\t", lineterminator="\n").writerows(
                [*([[each.name for each in fields(_Row)]] if new else []), *(astuple(each) for each in rows)]
            )
    return unreliable


def _failures_on(code: str, log: Path) -> dict[str, _Row]:
    if not log.exists():
        return {}
    with log.open(encoding="utf-8", newline="") as file:
        rows = [read_by_name(row, _Row) for row in csv.DictReader(file, delimiter="\t")]
    return {row.test: row for row in rows if (row.code, row.outcome) == (code, _FAILED)}


def _git(*words: str, index: Path | None) -> str:
    settings = os.environ if index is None else {**os.environ, "GIT_INDEX_FILE": str(index)}
    ran = subprocess.run(["git", *words], cwd=ROOT, env=settings, capture_output=True, text=True, check=True)
    return ran.stdout.strip()
