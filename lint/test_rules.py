import re
import subprocess
from collections.abc import Iterable
from pathlib import Path, PurePath

import pytest
from checkout import ROOT

from lint.between_files import PAGE, VIEWER, clashes, lines_kept_twice, past_the_door, same_names_in_a_folder
from lint.database_waits import waits
from lint.decision_records import misdirections
from lint.python_shapes import misshapes
from lint.rules import is_test, refusals

_ID = re.compile(r"^id: (.+)$", re.MULTILINE)
_PORT = "class Bank(Protocol):\n    def pay(self) -> None: ..."
_FAKE = "class FakeBank:\n    def pay(self) -> None: ..."
_LONG_LINE = "vite build --config vite.viewer.config.ts --logLevel warn"


def _rules(said: Iterable[str]) -> list[str]:
    return [line.split(": ")[1] for line in said]


def _placed(files: dict[str, str]) -> dict[PurePath, str]:
    return {PurePath(path): body for path, body in files.items()}


@pytest.mark.parametrize(
    ("rule", "files"),
    [
        ("hidden", {"src/a.py": "WAIT = 1", "src/b.py": "WAIT = 2\nfrom a import WAIT"}),
        ("hidden", {"src/a.py": "ONE, _TWO = 1, 2"}),
        ("hidden", {"src/a.py": "def joined(): ..."}),
        ("hidden", {"src/bank/fake.py": "SIGNED = 'yes'"}),
        ("fields", {"src/a.py": "_a = lambda self: {'x': self.x, 'y': self.y, 'z': self.z}"}),
        ("units", {"src/a.py": "_ANSWERS_WITHIN = 5"}),
        ("names", {"src/a.py": "_WAIT = 1", "src/b.py": "_WAIT = 1"}),
        ("inputs", {"src/a.py": "def _f(one: int | None = None): ..."}),
        ("inputs", {"src/a.py": "def _f(*, one: bool = False): ..."}),
        (
            "ids",
            {
                "src/a.py": "HostKey = NewType('HostKey', str)\ndef _f(host_key: str): ...",
                "src/b.py": "from a import HostKey",
            },
        ),
        (
            "ids",
            {
                "src/a.py": "HostKey = NewType('HostKey', str)\nclass _A:\n    old_host_key: str | None",
                "src/b.py": "from a import HostKey",
            },
        ),
        ("languages", {"src/a.py": "_MARKS = '。、'"}),
        ("fakes", {"src/bank/__init__.py": _PORT, "src/bank/fake.py": _FAKE, "src/test_a.py": _FAKE}),
    ],
)
def test_a_python_rule_refuses_its_breach(rule: str, files: dict[str, str]) -> None:
    python = _placed(files)
    assert _rules(misshapes(python, others={}, tests=[path for path in python if is_test(path)])) == [rule]


@pytest.mark.parametrize(
    ("files", "others"),
    [
        ({"src/a.py": "WAIT = 1", "src/b.py": "from a import WAIT"}, {}),
        ({"src/x/a.py": "WAIT = 1", "src/b.py": "from x import a\n_b = a.WAIT"}, {}),
        ({"src/x/__init__.py": "WAIT = 1", "src/b.py": "import x\n_b = x.WAIT"}, {}),
        ({"src/a.py": "WAIT = 1"}, {"scripts/run.sh": "python -c 'from a import WAIT'"}),
        ({"src/a.py": "def main(): ..."}, {}),
        ({"src/a.py": "_a = lambda self: {'x': self.x, 'y': self.y, 'z': self.other}"}, {}),
        ({"src/a.py": "_ANSWERS_WITHIN = timedelta(seconds=5)\n_WAIT_SECONDS = 5"}, {}),
        ({"src/a.py": "_WAIT = 1", "src/x/b.py": "_WAIT = 1"}, {}),
        ({"src/a.py": "@override\ndef _f(one: int | None = None): ..."}, {}),
        ({"src/a.py": "def _f(*, one: bool): ..."}, {}),
        ({"src/a.py": "_HostKey = NewType('HostKey', str)\ndef _f(host_key: _HostKey, key: str): ..."}, {}),
        ({"src/a.py": "_MARK = '。'"}, {}),
        ({"src/bank/__init__.py": _PORT, "src/bank/fake.py": _FAKE, "src/test_a.py": "class Told: ..."}, {}),
    ],
)
def test_a_python_rule_lets_the_nearest_right_code_be(files: dict[str, str], others: dict[str, str]) -> None:
    python = _placed(files)
    assert _rules(misshapes(python, others=_placed(others), tests=[path for path in python if is_test(path)])) == []


@pytest.mark.parametrize(
    ("rule", "files"),
    [
        ("looks", {"look/a.css": ".a { color: var(--gone); }"}),
        ("looks", {"look/a.ts": 'const a = tokenNumber("--gone");'}),
        ("looks", {"look/a.css": ".a { --b: 1; top: var(--b); }", "look/a.ts": 'tokenNumber("--b");'}),
        ("looks", {"look/a.css": ".speaker-1 {}", "core/a.ts": "const SPEAKER_COLOURS = 2;"}),
        ("names", {"core/a.ts": "type Shown = string;", "start/b.ts": "interface Shown {}"}),
        ("folders", {"parts/a.ts": "", "start/b.ts": 'import { a } from "../parts/a";'}),
        ("folders", {"core/a.ts": 'import { b } from "../world/read";'}),
        ("folders", {"look/hooks/a.ts": 'import { b } from "../../session/b";'}),
        ("folders", {"start/a.ts": 'const b = await import("../session/b");'}),
        ("folders", {"new/a.ts": ""}),
        ("folders", {"parts/a.ts": 'import { b } from "../wire/read";'}),
    ],
)
def test_a_rule_between_the_pages_files_refuses_its_breach(rule: str, files: dict[str, str]) -> None:
    assert _rules(clashes(_placed({f"{PAGE}/{path}": body for path, body in files.items()}))) == [rule]


@pytest.mark.parametrize(
    "files",
    [
        {"look/tokens.css": ":root { --there: 1; }", "look/a.css": ".a { top: var(--there); }"},
        {"look/a.css": ".a { top: var(--set); }", "look/a.ts": 'style.setProperty("--set", top);'},
        {"look/a.css": ".speaker-1 {}\n.speaker-2 {}", "core/a.ts": "const SPEAKER_COLOURS = 2;"},
        {
            "parts/a.ts": "",
            "start/b.ts": 'import { a } from "../parts/a";',
            "session/c.ts": 'import { a } from "../parts/a";',
        },
        {"core/a.ts": 'import { b } from "../wire/read";'},
        {"look/hooks/a.ts": 'import { b } from "../motion";'},
        {"page.tsx": 'import { b } from "./session/b";'},
    ],
)
def test_a_rule_between_the_pages_files_lets_the_nearest_right_code_be(files: dict[str, str]) -> None:
    assert _rules(clashes(_placed({f"{PAGE}/{path}": body for path, body in files.items()}))) == []


@pytest.mark.parametrize(("rules", "file"), [(["folders"], "core/place"), ([], "shown_elsewhere")])
def test_the_viewer_draws_the_page_through_its_one_door(rules: list[str], file: str) -> None:
    viewer = {f"{VIEWER}/a.tsx": f'import {{ a }} from "../../../../../{PAGE}/{file}";'}
    assert _rules(past_the_door(_placed(viewer))) == rules


@pytest.mark.parametrize(
    ("rules", "body"),
    [
        (["database"], "async def f():\n    with db.changing() as rows:\n        await ask()"),
        (["database"], "def f():\n    with db.changing() as rows:\n        yield rows"),
        ([], "async def f():\n    await ask()\n    with db.changing() as rows:\n        rows.add()"),
        ([], "async def f():\n    with db.reading() as rows:\n        await ask()"),
    ],
)
def test_nothing_waits_while_it_changes_the_database(rules: list[str], body: str) -> None:
    assert _rules(waits(_placed({"a.py": body}))) == rules


def test_a_class_named_twice_in_one_folder_is_refused_and_in_two_folders_is_not() -> None:
    assert _rules(same_names_in_a_folder(_placed({"a/b.py": "class Told: ...", "a/c.py": "class Told: ..."}))) == [
        "names"
    ]
    assert _rules(same_names_in_a_folder(_placed({"a/b.py": "class Told: ...", "c/d.py": "class Told: ..."}))) == []


def test_a_long_shell_line_kept_in_two_files_is_refused_and_a_short_one_is_not() -> None:
    assert _rules(lines_kept_twice(_placed({"a.sh": _LONG_LINE, "b.sh": f"  {_LONG_LINE}"}))) == ["names"]
    assert _rules(lines_kept_twice(_placed({"a.sh": "set -euo pipefail", "b.sh": "set -euo pipefail"}))) == []


@pytest.mark.parametrize(
    ("rules", "path", "body"),
    [
        (["comments"], "a.sql", "SELECT 1 -- why"),
        ([], "a.sql", "SELECT 1"),
        (["silencers"], "a.toml", "ignore = ['E501']"),
        ([], "a.toml", "select = ['E501']"),
        (["words"], "a.md", "Runpod rents it"),
        ([], "a.md", "RunPod rents it"),
        (["length"], "a.py", "x\n" * 401),
        ([], "test_a.py", "x\n" * 401),
        (["adrs"], "docs/adr/0001-a.md", "word " * 251),
        ([], "docs/adr/0001-a.md", "word " * 250),
        (["tests"], "a.test.tsx", ""),
        (["tests"], "a_test.py", ""),
        ([], "a.test.ts", ""),
        (["entry-commands"], "scripts/a", "source scripts/shared_shell/entry.sh\nmatch_lock_files\nexec run"),
        ([], "scripts/a", "source scripts/shared_shell/entry.sh\nmatch_lock_files\nrun"),
    ],
)
def test_a_rule_on_one_file_refuses_its_breach_and_nothing_near_it(rules: list[str], path: str, body: str) -> None:
    assert _rules(refusals(PurePath(path), body)) == rules


@pytest.mark.parametrize(
    ("rules", "said"),
    [
        (["adrs"], "As ADR 2 says"),
        ([], "As ADR 1 says"),
        (["adrs"], "See `src/gone.py`"),
        ([], "See `src/a.py`"),
    ],
)
def test_a_document_names_only_what_is_there(rules: list[str], said: str) -> None:
    documents = _placed({"docs/adr/0001-a.md": f"# 1. A\n\n{said}"})
    assert _rules(misdirections(documents, [*documents, PurePath("src/a.py")])) == rules


@pytest.mark.parametrize(
    ("refused", "view"),
    [
        (True, "const a = one(place) && two(place);"),
        (True, "const a = one(place) ?? two(place);"),
        (True, "const a = waits ? null : one(place);"),
        (False, "const a = one(place);"),
        (False, "const a = one(place) ?? 0;"),
        (False, "const a = waits ? null : <One />;"),
    ],
)
def test_a_view_only_draws_what_the_core_answers(tmp_path: Path, view: str, *, refused: bool) -> None:
    file = tmp_path / "view.tsx"
    file.write_text(f'import {{ one, two }} from "../core/place";\n{view}\n')
    ran = subprocess.run(["node", "lint/views.mjs", file], cwd=ROOT, capture_output=True, text=True, check=False)
    assert (": views: " in ran.stdout, ran.stderr) == (refused, "")


def test_each_pattern_has_examples_that_it_refuses_and_lets_be() -> None:
    patterns, examples = (
        {id for path in (ROOT / "lint" / folder).glob("*.yml") for id in _ID.findall(path.read_text())}
        for folder in ("patterns", "patterns_tested")
    )
    assert patterns == examples
    command = ["node_modules/.bin/ast-grep", "test", "--config=lint/sgconfig.yml", "--skip-snapshot-tests"]
    ran = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    assert ran.returncode == 0, ran.stdout
