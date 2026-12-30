import os
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pytest
from checkout import ROOT, kept_files

from lint.between_files import PAGE

_MOCKED = 'import { vi } from "vitest";\n\nexport const planted = vi;\n'
_PLACE = re.compile(r"^[\w-]+: (?:::\w+ .*?\bfile=)?([\w./-]+\.\w+)[:(,]", re.MULTILINE)
_SEVENTEEN = "\n".join(f"    def step_{number}(self) -> None: ..." for number in range(17))

_PLANTED: Mapping[str, tuple[str, str]] = {
    **{
        f"{folder}/planted_mock.ts": (_MOCKED, "Hand in the port's one fake")
        for folder in (
            "phone_page",
            *(f"{PAGE}/{name}" for name in ("account", "core", "look", "parts", "session", "start", "world")),
        )
    },
    f"{PAGE}/start/planted_icon.ts": ('export { Gear } from "@phosphor-icons/react";\n', "Take icons from"),
    f"{PAGE}/start/planted_timer.ts": ("setTimeout(() => location.reload());\n", "noRestrictedGlobals"),
    f"{PAGE}/start/planted_number.ts": ("export const planted = Math.min(4321, 1);\n", "noMagicNumbers"),
    f"{PAGE}/start/planted_library.ts": ('export { expect } from "vitest";\n', "noUndeclaredDependencies"),
    f"{PAGE}/start/planted_size.ts": ("export const planted = ResizeObserver;\n", "hears its sizes change only"),
    f"{PAGE}/start/planted_style.tsx": ("export const planted = <i style={{ top: 0 }} />;\n", ": looks.by-code: "),
    "phone_page/planted_type.ts": ('export const planted: number = "one";\n', "TS2322"),
    f"{PAGE}/start/planted_comment.ts": ("// why\n", "comments.ts"),
    f"{PAGE}/start/planted_pin.css": (".planted {\n  position: fixed;\n}\n", ": styles.says: "),
    f"{PAGE}/start/planted_colour.css": (".planted {\n  color: #fff;\n}\n", ": styles.says: "),
    f"{PAGE}/start/planted_corner.css": (".planted {\n  height: var(--over-r);\n}\n", ": styles.says: "),
    f"{PAGE}/start/planted_new_corner.css": (
        ".planted {\n  border-radius: var(--space-s);\n}\n",
        ": styles.says: ",
    ),
    f"{PAGE}/start/planted_loan.css": (
        ".planted {\n  --lent: calc(2 * var(--text-small));\n}\n",
        ": styles.says: ",
    ),
    f"{PAGE}/start/planted_flag.ts": (
        "const opens = (now: boolean) => now;\n\nexport const planted = () => opens(true);\n",
        ": flags.passed: ",
    ),
    f"{PAGE}/start/planted_view.ts": (
        'import type { Place } from "../core/place";\n\nexport const planted = ({ a, b }: { a: Place; b: Place }) => a && b;\n',
        ": views: ",
    ),
    "scripts/checks/planted_door.py": (
        "from voicewell.front_desk.sessions.life import Live\n\n_PLANTED = Live\n",
        "reaches past voicewell.front_desk.sessions",
    ),
    "scripts/planted.sh": ("#!/usr/bin/env bash\necho $1\n", "SC2086"),
    "src/voicewell/session/planted_url.py": ("import urllib.request\n", "banned-api"),
    "src/voicewell/session/planted_any.py": ("from typing import Any\n\n_PLANTED: Any = 1\n", "explicit-any"),
    "src/voicewell/session/planted_mac.py": ("import select\n\n_PLANTED = select.kqueue()\n", "attr-defined"),
    "src/voicewell/session/planted_class.py": (f"class Planted:\n{_SEVENTEEN}\n", ": sizes: "),
    "src/voicewell/session/planted_exec.py": ('exec("1")\n', "exec-builtin"),
    "src/voicewell/front_desk/planted_random.py": (
        "import random\n\n_PLANTED = random.random()\n",
        "suspicious-non-cryptographic-random-usage",
    ),
    f"{PAGE}/start/planted_inputs.ts": (
        "export const planted = (a: number, b: string, c: boolean, d: null) => [a, b, c, d];\n",
        "useMaxParams",
    ),
    "src/voicewell/session/planted_format.py": ("_PLANTED  =  1\n", "unformatted"),
    "src/voicewell/session/planted_dead.py": ("def _planted() -> None: ...\n", "unused function"),
    "src/voicewell/shared/planted_alone.py": ("_PLANTED = 1\n", ": folders: "),
    "src/voicewell/front_desk/website/planted_door.py": (
        "import voicewell.front_desk.sessions.life\n",
        "reaches past voicewell.front_desk.sessions",
    ),
    "src/voicewell/session/planted_shown.py": ("class PlantedShown:\n    planted_field: int\n", ": unread: "),
    "src/voicewell/session/planted_said.py": ("def _planted(text: str) -> str:\n    return text[::-1]\n", "unused"),
    "src/voicewell/session/planted_same.py": (
        'def _planted_too(text: str) -> str:\n    return "".join(reversed(text))\n',
        ": answers: ",
    ),
    "src/voicewell/test_planted.py": ("import voicewell.session.hearing\n", ": seams: "),
    "src/voicewell/front_desk/sessions/planted_stage.py": (
        "from voicewell.front_desk.sessions.life import Renting\n\n_PLANTED = Renting()\n",
        ": machines: Only voicewell.front_desk.sessions.life makes a Stage",
    ),
    "src/voicewell/front_desk/sessions/planted_cap.py": (
        "from voicewell.front_desk.sessions import Sessions\n\n\ndef _planted(on: Sessions) -> None:\n    on.cap = 5\n",
        ": changes: voicewell.front_desk.sessions.planted_cap.on.cap is set from outside",
    ),
    "src/voicewell/front_desk/sessions/planted_table.py": (
        (
            "from voicewell.front_desk.database import Database\n\n\n"
            "def _planted(on: Database) -> None:\n    on.read(object, \"UPDATE sessions SET stage = ''\")\n"
        ),
        ": tables: voicewell.front_desk.sessions.kept makes the table sessions",
    ),
    "src/voicewell/session/planted_flag.py": (
        "def _rings(*, loud: bool) -> bool:\n    return loud\n\n\n_LOUD = _rings(loud=True)\n",
        ": yes-or-no: ",
    ),
    "src/voicewell/session/planted_door.py": ("_PLANTED = vars(int)\n", ": back-doors: "),
    "src/voicewell/session/planted_keeper.py": (
        (
            "class _Planted:\n    def __init__(self) -> None:\n        self._now = 1\n\n"
            "    def one(self) -> None:\n        self._now = 2\n\n    def two(self) -> None:\n        self._now = 3\n"
        ),
        ": kept: ",
    ),
    "src/voicewell/front_desk/planted_paused.py": (
        (
            "from voicewell.front_desk.database import Database\n\n\ndef _planted(on: Database) -> None:\n"
            '    on.read(object, "CREATE TABLE IF NOT EXISTS paused (session INTEGER PRIMARY KEY)")\n'
        ),
        ": saved: paused is a table of its own",
    ),
    "src/voicewell/front_desk/planted_bucket.py": (
        'import boto3\n\n_PLANTED = boto3.client("s3")\n',
        ": outside: ",
    ),
    "src/voicewell/session/planted_case.py": (
        (
            "def _planted(one: int) -> int:\n    match one:\n        case 1:\n            return 1\n"
            "        case _:\n            return 2\n"
        ),
        ": cases: ",
    ),
    "src/voicewell/session/planted_states.py": (
        "from typing import NamedTuple\n\n\nclass _Planted(NamedTuple):\n    one: bool\n    two: bool\n",
        ": states: ",
    ),
    "src/voicewell/session/planted_machine.py": (
        (
            "import time\nfrom dataclasses import dataclass\n\n\n@dataclass(frozen=True)\nclass _On:\n    pass\n\n\n"
            "@dataclass(frozen=True)\nclass _Off:\n    pass\n\n\ntype _Planted = _On | _Off\n\n\n"
            "def after(planted: _Planted) -> _Planted:\n    return _Off() if time.gmtime().tm_hour else planted\n"
        ),
        ": deciders: This decides, and time waits",
    ),
    "src/voicewell/test_front_desk/test_planted.py": (
        "import voicewell.test_front_desk.test_accounts\n",
        "test_accounts is no interface",
    ),
}
_COPIED = "\n".join(f"export const planted{number} = (a: number): number => a * {number} + a;" for number in range(20))
_IMPORTS_ACROSS = "src/voicewell/session/planted_imports.py"


@dataclass(frozen=True)
class _Run:
    status: int
    said: str


@dataclass(frozen=True)
class _Runs:
    planted: _Run
    with_crashes: _Run
    with_a_breach_and_few_tools: _Run


@pytest.fixture(scope="module")
def runs(tmp_path_factory: pytest.TempPathFactory) -> _Runs:
    tools = os.environ["PATH"]
    with ThreadPoolExecutor() as side_by_side:
        planted = side_by_side.submit(_linted, _with_breaches(tmp_path_factory.mktemp("planted")), tools=tools)
        crashed = side_by_side.submit(_linted, _with_crashes(tmp_path_factory.mktemp("crashed")), tools=tools)
        few = side_by_side.submit(
            _linted, _with_a_breach_and_few_tools(tmp_path_factory.mktemp("few_tools")), tools="/usr/bin:/bin"
        )
        return _Runs(planted.result(), with_crashes=crashed.result(), with_a_breach_and_few_tools=few.result())


def _with_breaches(folder: Path) -> Path:
    top = _copied(folder)
    for path, (body, _) in _PLANTED.items():
        (top / path).write_text(body)
    (top / _IMPORTS_ACROSS).write_text("import voicewell.gpus\n")
    for name in ("one", "two"):
        (top / f"{PAGE}/start/planted_copy_{name}.ts").write_text(f"{_COPIED}\n")
    return top


def _with_crashes(folder: Path) -> Path:
    top = _copied(folder)
    commands = top / "node_modules/.bin"
    for name in ("knip", "jscpd"):
        (commands / name).unlink()
    (commands / "knip").write_text("#!/bin/sh\nexit 3\n")
    (commands / "knip").chmod(0o755)
    return top


def _with_a_breach_and_few_tools(folder: Path) -> Path:
    top = _copied(folder)
    shutil.rmtree(top / "node_modules/.bin")
    (top / "planted.toml").write_text("# why\n")
    return top


def _copied(top: Path) -> Path:
    for path in kept_files():
        (top / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / path, top / path)
    _link_libraries(top)
    subprocess.run(["git", "init", "--quiet"], cwd=top, check=True)
    return top


def _linted(top: Path, *, tools: str) -> _Run:
    types_read = top.with_name(f"{top.name}_types_read")
    if (ROOT / ".mypy_cache").is_dir():
        shutil.copytree(ROOT / ".mypy_cache", types_read)
    settings = {**os.environ, "MYPY_CACHE_DIR": str(types_read), "PATH": tools}
    ran = subprocess.run(
        [sys.executable, "-m", "lint.run"], cwd=top, env=settings, capture_output=True, text=True, check=False
    )
    return _Run(ran.returncode, ran.stdout + ran.stderr)


def _link_libraries(top: Path) -> None:
    libraries = top / "node_modules"
    (libraries / ".bin").mkdir(parents=True)
    for library in (ROOT / "node_modules").iterdir():
        if not library.name.startswith("."):
            (libraries / library.name).symlink_to(library)
    for command in (ROOT / "node_modules/.bin").iterdir():
        (libraries / ".bin" / command.name).symlink_to(command.resolve())


@pytest.mark.parametrize("path", _PLANTED)
def test_a_breach_is_refused_where_it_is_planted(runs: _Runs, path: str) -> None:
    _, says = _PLANTED[path]
    said = [line for line in runs.planted.said.splitlines() if path in line]
    assert any(says in line for line in said), said


def test_an_import_across_programs_is_refused(runs: _Runs) -> None:
    assert re.search(
        r"^lint-imports: A session knows nothing of GPUs being rented.* BROKEN$", runs.planted.said, re.MULTILINE
    )


def test_unused_and_copied_code_is_refused(runs: _Runs) -> None:
    said = runs.planted.said.splitlines()
    assert any(line.startswith("knip: ") and "planted_mock.ts" in line for line in said)
    assert any(line.startswith("jscpd: ") and "planted_copy" in line for line in said)


def test_nothing_but_what_was_planted_is_refused(runs: _Runs) -> None:
    assert runs.planted.status == 1
    places = _PLACE.findall(runs.planted.said)
    assert len(places) > 0
    assert [place for place in places if "planted" not in place] == []


def test_a_tool_that_says_nothing_or_is_not_there_never_passes(runs: _Runs) -> None:
    crashed = re.findall(r"^([\w-]+): couldn't run", runs.with_crashes.said, re.MULTILINE)
    assert (runs.with_crashes.status, crashed) == (2, ["knip", "jscpd"])


def test_a_tool_that_is_not_there_hides_no_breach(runs: _Runs) -> None:
    ran = runs.with_a_breach_and_few_tools
    assert "planted.toml:1: comments: " in ran.said
    assert "ruff: couldn't run" in ran.said
    assert ran.status == 1
