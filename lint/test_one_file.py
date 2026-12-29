from collections.abc import Sequence
from pathlib import PurePath

import pytest

from lint.rules import refusals
from lint.sizes import too_large
from lint.waiting import counts_and_waits

_KINDS = "def f(a: int) -> int:\n    match a:\n" + "".join(
    f"        case {one}:\n            return {one}\n" for one in range(9)
)


@pytest.mark.parametrize(
    ("rules", "body"),
    [
        (["sizes"], "def f(a: int) -> int:\n" + "    if a:\n        return a\n" * 6),
        (["sizes"], "def f(a: int) -> None:\n" + "    if a:\n        print(a)\n" * 8),
        (["sizes"], f"{_KINDS}{'            if a:\n                a = 1\n' * 7}"),
        ([], _KINDS),
        ([], "def f(a: int) -> int:\n" + "    if a:\n        return a\n" * 5),
        (["sizes"], "class A:\n" + "".join(f"    def m{one}(self) -> None: ...\n" for one in range(15))),
        ([], "class A:\n" + "".join(f"    def _m{one}(self) -> None: ...\n" for one in range(15))),
    ],
)
def test_a_function_or_a_class_is_too_large_unless_a_match_makes_it_so(rules: Sequence[str], body: str) -> None:
    said = [line.split(": ")[1] for line in too_large({PurePath("src/a.py"): body})]
    assert said == rules


@pytest.mark.parametrize(
    ("rules", "path", "body"),
    [
        (["comments"], "a.sql", "SELECT 1 -- why"),
        ([], "a.sql", "SELECT 1"),
        (["silencers"], "a.toml", "ignore = ['E501']"),
        ([], "a.toml", "select = ['E501']"),
        (["silencers"], "lint/ruff.toml", 'ignore = [\n    "eval",\n]'),
        ([], "lint/ruff.toml", 'ignore = [\n    "print",\n]'),
        (["silencers"], "lint/biome-settings.json", '"noEval": "off"'),
        ([], "lint/biome-settings.json", '"noTernary": "off"'),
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
        (["entry-commands"], "scripts/a", "source scripts/shared_shell/entry.sh\n  match_lock_files"),
        (["tables"], "a.sh", "fly ssh console --command 'sqlite3 desk.sqlite3'"),
        (["tables"], "a.yml", "run: psql -c \"UPDATE sessions SET stage = ''\""),
        ([], "a.sh", "echo 'update the sessions, then set the stage'"),
        (["entry-commands"], "scripts/git-hooks/a", "source scripts/shared_shell/entry.sh\nrun"),
        ([], "scripts/git-hooks/a", "(\n  source scripts/shared_shell/entry.sh\n  match_lock_files\n)"),
    ],
)
def test_a_rule_on_one_file_refuses_its_breach_and_nothing_near_it(rules: Sequence[str], path: str, body: str) -> None:
    assert [line.split(": ")[1] for line in refusals(PurePath(path), body)] == rules


@pytest.mark.parametrize(
    ("rules", "step"),
    [
        (["waiting"], "tries += 1"),
        (["waiting"], "is_late = True"),
        ([], "tries = tries_so_far()"),
        ([], "seen |= {tries: tries}"),
    ],
)
def test_a_loop_that_waits_keeps_no_count(rules: Sequence[str], step: str) -> None:
    body = f"async def looks() -> None:\n    while True:\n        await rests()\n        {step}\n"
    assert [line.split(": ")[1] for line in counts_and_waits({PurePath("src/voicewell/desk/a.py"): body})] == rules
