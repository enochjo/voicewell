import re
import subprocess
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path, PurePath

import pytest
from checkout import ROOT

from lint.between_files import (
    PAGE,
    addresses_kept_twice,
    clashes,
    lines_kept_twice,
    same_names_in_a_folder,
)
from lint.database_waits import waits
from lint.decision_records import misdirections
from lint.one_place import formats_written_twice, kept_twice
from lint.rules import comments_below_the_top, refusals
from lint.same_answers import alike
from lint.shallow import shallows
from lint.waiting import decides_and_waits

_ID = re.compile(r"^id: (.+)$", re.MULTILINE)
_LONG_LINE = "vite build --config vite.config.ts --logLevel warn --clearScreen"


def rules_of(said: Iterable[str]) -> list[str]:
    return [line.split(": ")[1] for line in said]


def broken_in(file: Path, body: str, *, by: str) -> list[str]:
    file.write_text(body, encoding="utf-8")
    ran = subprocess.run(["node", by, file], cwd=ROOT, capture_output=True, text=True, check=False)
    assert not ran.stderr
    return rules_of(ran.stdout.splitlines())


def placed(files: Mapping[str, str]) -> dict[PurePath, str]:
    return {PurePath(path): body for path, body in files.items()}


@pytest.mark.parametrize(
    ("rule", "files"),
    [
        ("looks", {"look/a.css": ".a { color: var(--gone); }"}),
        ("looks", {"look/a.ts": 'const a = tokenNumber("--gone");'}),
        ("looks", {"look/a.ts": 'const a = timed("--motion-gone");'}),
        ("looks", {"look/a.ts": 'const a = "scale(var(--gone))";'}),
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
def test_a_rule_between_the_pages_files_refuses_its_breach(rule: str, files: Mapping[str, str]) -> None:
    assert rules_of(clashes(placed({f"{PAGE}/{path}": body for path, body in files.items()}))) == [rule]


@pytest.mark.parametrize(
    "files",
    [
        {"look/tokens.css": ":root { --there: 1; }", "look/a.css": ".a { top: var(--there); }"},
        {"look/tokens.css": ":root { --ease-in: ease; }", "look/a.ts": "type Ease = `--ease-${string}`;"},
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
def test_a_rule_between_the_pages_files_lets_the_nearest_right_code_be(files: Mapping[str, str]) -> None:
    assert rules_of(clashes(placed({f"{PAGE}/{path}": body for path, body in files.items()}))) == []


@pytest.mark.parametrize(
    ("rules", "body"),
    [
        (["database"], "async def f():\n    with db.changing() as rows:\n        await ask()"),
        (["database"], "def f():\n    with db.changing() as rows:\n        yield rows"),
        ([], "async def f():\n    await ask()\n    with db.changing() as rows:\n        rows.add()"),
        ([], "async def f():\n    with db.reading() as rows:\n        await ask()"),
    ],
)
def test_nothing_waits_while_it_changes_the_database(rules: Sequence[str], body: str) -> None:
    assert rules_of(waits(placed({"a.py": body}))) == rules


_DESK, _BANK = "src/voicewell/desk/a.py", "src/voicewell/bank/a.py"
_ENDS = "class A:\n    def end(self): self._ended = True"
_MEETS = "def f():\n    try:\n        pay()\n    except BankFailed:\n        say()"
_MEETS_ANY = _MEETS.replace("BankFailed", "(Exception, ValueError)")
_READS = "return Decimal(shown.removeprefix('$'))"
_PASSES_ON = _MEETS.replace("say()", "raise Refused from None")


@pytest.mark.parametrize(
    ("rules", "files"),
    [
        (["facts"], {_DESK: _ENDS, "src/voicewell/desk/b.py": "class B:\n    def stop(self): self.ended = False"}),
        (["facts"], {_DESK: _ENDS, "src/voicewell/desk/b.py": "class B:\n    def go(self): self._ended = Event()"}),
        ([], {_DESK: _ENDS, _BANK: "class B:\n    def stop(self): self.ended = False"}),
        ([], {_DESK: _ENDS, "src/voicewell/desk/b.py": "class B:\n    def stop(self): self.ended = now()"}),
        (["fields"], {_DESK: "class A:\n    left: int\n    top: int\n_SIDES = ('left', 'top')"}),
        ([], {_DESK: "class A:\n    left: int\n    top: int\n_SIDES = ('left', 'top', 'right')"}),
        ([], {_DESK: "class A:\n    left: int\n    top: int", _BANK: "_SIDES = ('left', 'top')"}),
        (["settings"], {_DESK: "class A:\n    host_key: str", _BANK: "def f(given): return given['HOST_KEY']"}),
        (["settings"], {_DESK: "_A = {'HOST_KEY': 1}", _BANK: "def f(given): return given['HOST_KEY']"}),
        ([], {_DESK: "_A = {'HOST_KEY': 1}", "src/voicewell/desk/b.py": "def f(given): return given['HOST_KEY']"}),
        (["failures"], {_DESK: _MEETS, "src/voicewell/desk/b.py": _MEETS}),
        (["failures"], {_DESK: f"{_MEETS_ANY}\n{_MEETS_ANY}"}),
        (["numbers"], {_DESK: f"def dollars(shown):\n    {_READS}"}),
        (["numbers"], {_DESK: f"class Cents:\n    def typed(shown):\n        {_READS}"}),
        ([], {_DESK: f"class Cents:\n    def __str__(self): ...\n    def typed(shown):\n        {_READS}"}),
        ([], {_DESK: f"class Old:\n    def price(self, shown):\n        {_READS}\n_a = read_any_version(kept, Old)"}),
        ([], {"src/voicewell/bank/adapter.py": f"def dollars(shown):\n    {_READS}"}),
        ([], {_DESK: "def whole(typed):\n    return int(typed)"}),
        ([], {_DESK: "class A:\n    class B:\n        def end(self): self._ended = True"}),
        ([], {_DESK: "_A = failed.code == 'NOT_FOUND'", _BANK: "_B = failed.code == 'NOT_FOUND'"}),
        ([], {_DESK: _MEETS, _BANK: _MEETS}),
        ([], {_DESK: _MEETS, "src/voicewell/desk/main.py": _MEETS}),
        ([], {_DESK: _MEETS, "src/voicewell/desk/b.py": _PASSES_ON}),
        ([], {_DESK: f"{_MEETS_ANY}\n{_MEETS_ANY}".replace("Exception", "KeyError")}),
    ],
)
def test_a_program_keeps_each_fact_name_and_failure_in_one_place(
    rules: Sequence[str], files: Mapping[str, str]
) -> None:
    assert rules_of(kept_twice(placed(files))) == rules


@pytest.mark.parametrize(
    ("rules", "one", "other"),
    [
        (["formats"], "a if n == 1 else f'{a} {n}'", "self.name if at[0] == 1 else f'{self.name} {at[0]}'"),
        (["formats"], "f'{a}s' if n else ''", "f'{b}s' if many else ''"),
        ([], "a if n == 1 else f'{a} {n}'", "a if n == 1 else f'{a}-{n}'"),
        ([], "a if n == 1 else f'{a} {n}'", "a if n == 2 else f'{a} {n}'"),
        ([], "f'{a} {n}'", "f'{b} {m}'"),
        ([], "a if n == 1 else b", "a if n == 1 else b"),
    ],
)
def test_text_written_one_of_two_ways_is_written_so_in_one_file(rules: Sequence[str], one: str, other: str) -> None:
    assert rules_of(formats_written_twice(placed({"src/a.py": one, "src/test_a.py": other}))) == rules
    assert rules_of(formats_written_twice(placed({"src/a.py": f"{one}\n{one}"}))) == []


_BY_TYPE: Mapping[str, str] = {
    "src/voicewell/bank/__init__.py": """
from dataclasses import dataclass
from typing import Protocol

from voicewell.bank.till import counted

@dataclass(frozen=True)
class Note:
    cents: int
    said: str
    unread: str

class Vault(Protocol):
    def taken(self, cents: int) -> int: ...

def shows_a_hidden_file(cents: int) -> int:
    return counted(cents)

class Teller:
    def __init__(self, vault: Vault) -> None:
        self._vault = vault

    def note(self, key: str) -> Note | None:
        return Note(1, key, "") if key else None

    def passes_on(self, cents: int) -> int:
        return self._vault.taken(cents)

    def adds_one(self, more: int) -> int:
        return self._vault.taken(more + 1)

    def kept(self, key: str, most: int, least: int) -> str:
        return key[least:most]

    def every(self) -> list[int]:
        return [self._vault.taken(1), self.adds_one(len(self.kept("c", 5, 2))), *map(self.passes_on, (2, 3)), self.passes_on(len(self.every()))]
""",
    "src/voicewell/bank/till.py": """
def counted(cents: int) -> int:
    return cents + 1
""",
    "src/voicewell/desk/a.py": """
from voicewell.bank import Teller, shows_a_hidden_file

def one(teller: Teller) -> str:
    note = teller.note("one")
    if note is None:
        raise SystemExit("There is no note")
    teller.kept("a", 5, 1)
    return note.said

def other(teller: Teller, more: int) -> int:
    note = teller.note("other")
    teller.kept("b", 5, more)
    teller.every()
    if note is None:
        raise SystemExit("There is no note")
    return note.cents

def counts(cents: int) -> int:
    return shows_a_hidden_file(cents) + 1

def third(teller: Teller) -> int:
    return 0 if (note := teller.note("third")) is None else note.cents
""",
    "src/voicewell/test_desk.py": """
from voicewell.bank import Note, Teller

def test_reads(note: Note, teller: Teller) -> None:
    assert note.unread == teller.kept("c", 9, 1)
""",
}


def test_an_interface_shows_nothing_that_no_caller_needs() -> None:
    assert [line.rsplit(". ", 1)[0] for line in shallows(placed(_BY_TYPE), shell="")] == [
        "src/voicewell/bank/__init__.py:11: unread: Nothing but a test reads unread of Note",
        "src/voicewell/bank/__init__.py:16: passed-on: shows_a_hidden_file only passes its call on to bank.till.counted",
        "src/voicewell/bank/__init__.py:26: passed-on: passes_on only passes its call on to bank.Vault.taken",
        "src/voicewell/bank/__init__.py:32: same-input: Every caller but a test gives kept 5 as its most",
        "src/voicewell/desk/a.py:15: met-twice: src/voicewell/desk/a.py:6 meets a missing note the same way",
    ]


_RIGHT_BY_TYPE: Mapping[str, str] = {
    "src/voicewell/bank/__init__.py": """
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Protocol

from voicewell.bank.kept import Till

@dataclass(frozen=True)
class Visit:
    sender: str
    weekday: int

@dataclass(frozen=True, order=True)
class Rank:
    place: int

class Clock(Protocol):
    rate: int
    def ticks(self, times: int) -> int: ...

@dataclass(frozen=True)
class Slowed:
    clock: Clock
    rate: int

    def ticks(self, times: int) -> int:
        return self.clock.ticks(times)

class Desk:
    def __init__(self) -> None:
        self._kept = Till()

    def given(self, cents: int) -> int:
        self._kept.given(cents)
        return self._kept.holds

def waits(seconds: int) -> int:
    return seconds + 1

def all_waits(them: Iterable[int], best: Rank, other: Rank) -> list[int]:
    seen: set[Visit] = {Visit("ann", 1)}
    return [waits(5), len(seen), best < other, *map(waits, them)]
""",
    "src/voicewell/bank/kept.py": """
class Till:
    holds = 0

    def given(self, cents: int) -> None:
        self.holds += cents
""",
    "src/voicewell/desk/main.py": """
from voicewell.bank import Clock, Desk, Rank, Slowed, all_waits

def main(clock: Clock, desk: Desk, more: int) -> int:
    slow = Slowed(clock, 1)
    return clock.rate + slow.ticks(more) + desk.given(more) + len(all_waits([], Rank(1), Rank(2)))
""",
}


def test_an_interface_that_its_callers_need_is_let_be() -> None:
    assert list(shallows(placed(_RIGHT_BY_TYPE), shell="")) == []


@pytest.mark.parametrize(
    "meets",
    [
        "if not note:\n        raise SystemExit('none')\n    return note",
        "if note is not None:\n        return note\n    raise SystemExit('none')",
        "if note is None:\n        raise SystemExit('none')\n    return note",
    ],
)
def test_a_missing_answer_met_alike_is_refused_however_it_is_spelled(meets: str) -> None:
    asks = "def noted(key: str) -> str | None:\n    return key or None\n"
    asks += "".join(f"def {name}(key: str) -> str:\n    note = noted(key)\n    {meets}\n" for name in ("one", "other"))
    assert rules_of(shallows(placed({"src/voicewell/bank/a.py": asks}), shell="")) == ["met-twice"]


_WAITS = "import asyncio\nclass Desk:\n    def __init__(self) -> None:\n        {begun}\n"


@pytest.mark.parametrize(
    ("rules", "begun", "method"),
    [
        (["waiting"], "self._open = True", "async def shut(self) -> None:\n        self._open = False"),
        (
            ["waiting"],
            "self._seen: set[int] = set()",
            "async def sees(self, one: int) -> None:\n        self._seen.add(one)",
        ),
        (
            ["waiting"],
            "self._at = {}",
            "async def puts(self, one: int) -> None:\n        self._at[one] = await asyncio.sleep(0)",
        ),
        (["waiting"], "self._seen = dict.fromkeys((1, 2))", "async def sees(self) -> None:\n        self._seen.pop(1)"),
        (["waiting"], "self._now = Now()", "async def shut(self) -> None:\n        self._now.open = False"),
        (
            ["waiting"],
            "self._woken: dict[int, asyncio.Event] = {}",
            "async def ends(self, one: int) -> None:\n        del self._woken[one]",
        ),
        (
            ["waiting"],
            "self._seen = set[int]()",
            "async def sees(self, one: int) -> None:\n        seen = self._seen\n        seen.add(one)",
        ),
        (
            ["waiting"],
            "self._seen = given or []",
            "async def sees(self, one: int) -> None:\n        self._seen.append(one)",
        ),
        (
            ["waiting"],
            "self._seen = set[int]()",
            "async def sees(self, one: int) -> None:\n        seen: set[int] = self._seen\n        seen |= {one}",
        ),
        (
            ["waiting"],
            "self._seen = set[int]()",
            "async def sees(self, one: int) -> None:\n        (seen := self._seen).add(one)",
        ),
        (["waiting"], "self._seen = WeakSet[Seen]()", "async def sees(self) -> None:\n        self._seen.clear()"),
        (["waiting"], "self._due = [2, 1]", "async def sorts(self) -> None:\n        self._due.sort()"),
        (["waiting"], "self._due = [2, 1]", "async def puts(self) -> None:\n        heapq.heappush(self._due, 0)"),
        (["waiting"], "self._now = 1", "async def turns(self) -> None:\n        [(self._now, _), *_] = await both()"),
        (
            ["waiting"],
            "self._at = asyncio.get_running_loop().time()",
            "async def waits(self) -> None:\n        self._at = 0",
        ),
        (["waiting"], "self._now = 1", "async def turns(self) -> None:\n        async for self._now in each(): ..."),
        (["waiting"], "self._now = 1", "async def turns(self) -> None:\n        async with one() as self._now: ..."),
        ([], "self._open = True", "def shut(self) -> None:\n        self._open = False"),
        (
            [],
            "self._seen = set[int]()",
            "async def sees(self, one: int) -> None:\n        seen = self._seen\n        seen = {*seen}\n        seen.add(one)",
        ),
        (
            [],
            "self._work: None | asyncio.Task[None] = None",
            "async def ends(self) -> None:\n        self._work = None",
        ),
        ([], "self._open = True", "async def looks(self) -> None:\n        now = self._open\n        now = False"),
        ([], "self._open = True", "async def waits(self) -> bool:\n        return self._open"),
        ([], "self._bank = Bank()", "async def sees(self, one: int) -> None:\n        self._bank.add(one)"),
        ([], "self._work = set[asyncio.Task[None]]()", "async def ends(self) -> None:\n        self._work.clear()"),
    ],
)
def test_a_class_that_waits_keeps_no_changing_fact(rules: Sequence[str], begun: str, method: str) -> None:
    desk = f"{_WAITS.format(begun=begun)}    {method}\n"
    assert rules_of(decides_and_waits(placed({"src/voicewell/desk/a.py": desk}))) == rules


@pytest.mark.parametrize(("rules", "kept_by"), [(["waiting"], "VoiceId"), ([], "str")])
def test_an_adapter_keeps_nothing_about_ours_while_it_waits(rules: Sequence[str], kept_by: str) -> None:
    adapter = (
        f"class Web:\n    def __init__(self) -> None:\n        self._kept: dict[{kept_by}, int] = {{}}\n"
        "    async def keep(self, voice) -> None:\n        self._kept[voice] = await ask()\n"
    )
    files = {"src/voicewell/ids.py": 'VoiceId = NewType("VoiceId", str)', "src/voicewell/desk/adapter.py": adapter}
    assert rules_of(decides_and_waits(placed(files))) == rules


def _raises(text: str) -> str:
    if not text:
        raise SystemExit(text)
    return f"“{text}”"


def test_two_functions_that_answer_alike_are_refused_unless_one_asks_the_other() -> None:
    places = {
        "a.py:1: lowered": str.lower,
        "b.py:1: casefolded": str.casefold,
        "c.py:1: raises": _raises,
        "d.py:1: shouted": str.upper,
        "e.py:1: length": len,
    }
    apart = dict.fromkeys(places, frozenset[str]())
    assert rules_of(alike(places, asks=apart)) == ["answers"]
    assert rules_of(alike(places, asks={**apart, "b.py:1: casefolded": {"lowered"}})) == []


def test_a_class_named_twice_in_one_folder_is_refused_and_in_two_folders_is_not() -> None:
    assert rules_of(same_names_in_a_folder(placed({"a/b.py": "class Told: ...", "a/c.py": "class Told: ..."}))) == [
        "names"
    ]
    assert rules_of(same_names_in_a_folder(placed({"a/b.py": "class Told: ...", "c/d.py": "class Told: ..."}))) == []


@pytest.mark.parametrize(
    ("rules", "files"),
    [
        (["names"], {"src/a.py": '_BANK = "https://api.bank.com"', "b.sh": "BANK=https://api.bank.com"}),
        (["names"], {"a.toml": 'url = "https://bank.com/v1"', "b.sh": "ask --at https://bank.com/v1 --now"}),
        ([], {"src/a.py": '_BANK = "https://api.bank.com/v1"', "b.sh": "ask https://api.bank.com/v2"}),
        ([], {"src/a.py": '_BANK = "https://api.bank.com/v1"', "b.sh": 'ask "https://api.bank.com/v1/$path"'}),
        ([], {"src/a.py": '_A, _B = "https://bank.com", "https://bank.com"'}),
        ([], {"src/a.py": '_BANK = "https://bank.com"', "src/fake.py": 'BANK = "https://bank.com"'}),
        ([], {"src/a.py": '_BANK = "https://bank.com"', "src/faked.py": 'BANK = "https://bank.com"'}),
        ([], {"src/a.py": '_BANK = "https://bank.com"', "README.md": "See https://bank.com"}),
    ],
)
def test_an_address_is_kept_in_one_source_file(rules: Sequence[str], files: Mapping[str, str]) -> None:
    assert rules_of(addresses_kept_twice(placed(files))) == rules


def test_a_long_shell_line_kept_in_two_files_is_refused_and_a_short_one_is_not() -> None:
    assert rules_of(lines_kept_twice(placed({"a.sh": _LONG_LINE, "b.sh": f"  {_LONG_LINE}"}))) == ["names"]
    assert rules_of(lines_kept_twice(placed({"a.sh": "set -euo pipefail", "b.sh": "set -euo pipefail"}))) == []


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
        ([], "a.ts", 'import { runpod } from "./runpod";'),
        (["words"], "a.ts", 'const a = "Couldn\'t load saved voices.";'),
        (["words"], "a.html", "<dt>Delete a remembered\n  voice</dt>"),
        ([], "a.py", "saved_voices = remembered(voices)"),
        ([], "a.html", "<dt>Remembered people</dt>"),
        (["words"], "a.tsx", '<Row label="My language" />'),
        (["length"], "a.py", "x\n" * 401),
        ([], "test_a.py", "x\n" * 401),
        (["adrs"], "docs/adr/0001-a.md", "word " * 151),
        ([], "docs/adr/0001-a.md", "word " * 150),
        (["tests"], "a.test.tsx", ""),
        (["tests"], "a_test.py", ""),
        ([], "a.test.ts", ""),
        (["entry-commands"], "scripts/a", "source scripts/shared_shell/entry.sh\nmatch_lock_files\nexec run"),
        ([], "scripts/a", "source scripts/shared_shell/entry.sh\nmatch_lock_files\nrun"),
        (["entry-commands"], "scripts/a", "source scripts/shared_shell/entry.sh\n  match_lock_files"),
        (["entry-commands"], "scripts/git-hooks/a", "source scripts/shared_shell/entry.sh\nrun"),
        ([], "scripts/git-hooks/a", "(\n  source scripts/shared_shell/entry.sh\n  match_lock_files\n)"),
    ],
)
def test_a_rule_on_one_file_refuses_its_breach_and_nothing_near_it(rules: Sequence[str], path: str, body: str) -> None:
    assert rules_of(refusals(PurePath(path), body)) == rules


@pytest.mark.parametrize(
    ("said", "generated"),
    [
        (["a.ts:4: comments"], "// Generated from a.\n// Not edited.\n\n// Why.\nexport const A = 1;\n"),
        (["a.ts:3: comments"], "// Generated from a.\n\n/** @public */\nexport const A = 1;\n"),
        ([], '// Generated from a.\n// Not edited.\n\nexport const A = "https://a // b";\n'),
    ],
)
def test_a_generated_file_has_comments_only_at_its_top(said: Sequence[str], generated: str) -> None:
    refused = comments_below_the_top(PurePath("a.ts"), generated)
    assert [line.rsplit(": ", 1)[0] for line in refused] == said


@pytest.mark.parametrize(
    ("rules", "said", "other"),
    [
        (["adrs"], "As ADR 2 says", "0003-b.md"),
        ([], "As ADR 1 says", "0003-b.md"),
        (["adrs"], "See `src/gone.py`", "0003-b.md"),
        ([], "See `src/a.py`", "0003-b.md"),
        (["adrs"], "A", "0001-b.md"),
    ],
)
def test_a_record_shares_its_number_with_no_other_and_names_only_what_is_there(
    rules: Sequence[str], said: str, other: str
) -> None:
    documents = placed({"docs/adr/0001-a.md": f"# 1. A\n\n{said}", f"docs/adr/{other}": f"# {int(other[:4])}. B"})
    assert rules_of(misdirections(documents, [*documents, PurePath("src/a.py")])) == rules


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
    body = f'import {{ one, two }} from "../core/place";\n{view}\n'
    assert (broken_in(tmp_path / "view.tsx", body, by="lint/views.mjs") == ["views"]) is refused


@pytest.mark.parametrize(
    ("rules", "asks"),
    [
        (["asked-around"], "const a = oneShown(page) === null ? null : twoShown(page);"),
        (["asked-around"], "const a = oneShown(page).ended ? twoShown(page) : null;"),
        (["asked-around"], "const a = oneShown(page) === null ? null : (twoShown(page)?.button ?? null);"),
        (["asked-around"], "const a = oneShown(page) === null ? undefined : twoShown(page);"),
        (["asked-around"], "const a = oneShown(page) && twoShown(page);"),
        (["asked-around"], "const { ended } = oneShown(page);\nconst a = ended ? twoShown(page) : null;"),
        (["asked-around"], "const one = oneShown(page);\nif (one !== null) {\n  draw(twoShown(page));\n}"),
        ([], "const a = twoShown(page);"),
        ([], "const a = oneShown(page) && twoShown(page) === null;"),
        ([], "const a = waits ? null : twoShown(page);"),
        ([], "if (oneShown(page) === null) {\n  draw();\n}\ntwoShown(page);"),
        ([], "const a = oneShown(page) === null ? null : drawn(page);"),
        (["passed-on"], "const two = (page) => twoShown(page);"),
        (["passed-on"], "export function two(page) {\n  return twoShown(page);\n}"),
        ([], "const two = (page) => twoShown(page, NOW);"),
        ([], "const two = (page) => twoShown(page).name;"),
    ],
)
def test_whoever_asks_the_core_neither_guards_it_nor_only_passes_on(
    tmp_path: Path, rules: Sequence[str], asks: str
) -> None:
    body = f'import {{ oneShown, twoShown }} from "./page/src/core/place";\n{asks}\n'
    assert broken_in(tmp_path / "played.ts", body, by="lint/asks_of_core.mjs") == rules


def test_each_pattern_has_examples_that_it_refuses_and_lets_be() -> None:
    patterns, examples = (
        {named for path in (ROOT / "lint" / folder).glob("*.yml") for named in _ID.findall(path.read_text())}
        for folder in ("patterns", "patterns_tested")
    )
    assert patterns == examples
    command = ["node_modules/.bin/ast-grep", "test", "--config=lint/sgconfig.yml", "--skip-snapshot-tests"]
    ran = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    assert ran.returncode == 0, ran.stdout
