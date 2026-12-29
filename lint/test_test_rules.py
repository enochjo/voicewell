from collections.abc import Mapping, Sequence
from pathlib import PurePath

import grimp
import pytest

from lint.claims import hollow
from lint.folders import misfiled, used_further_in
from lint.glossary import misnamed
from lint.ports import stood_in_for_twice
from lint.python_shapes import misshapes

_APP: Mapping[PurePath, str] = {PurePath("src/voicewell/desk/a.py"): 'SAYS = "Your Credits have run out."'}
_ASKED = "class Bank(Protocol):\n    def pay(self) -> None: ..."
_REACHES = "class WebBank:\n    def pay(self) -> None: ..."
_MADE_UP = "class FakeBank:\n    def pay(self) -> None: ..."
_BANK: Mapping[str, str] = {
    "src/bank/__init__.py": _ASKED,
    "src/bank/adapter.py": _REACHES,
    "src/bank/fake.py": _MADE_UP,
}


def _rules(said: Sequence[str]) -> list[str]:
    return [line.split(": ")[1] for line in said]


def _test(body: str) -> str:
    return f"def test_it_pays_each_bill_once(found):\n    {body}\n"


@pytest.mark.parametrize(
    "body",
    [
        _test("assert all(each.paid for each in found)"),
        _test("assert not any(each.owed for each in found)"),
        _test("late = [each for each in (1, 2) if each > 3]\n    assert all(late)"),
        _test("for each in found:\n        assert each.paid"),
        _test("if found:\n        assert found.paid"),
        _test("for one, other in zip((1,), found):\n        assert one == other"),
        _test("try:\n        pass\n    except ValueError:\n        assert True"),
        _test("assert found == 'your Credits: Your Credits have run out.'"),
        _test("assert 'Credits have run out' in found"),
        _test("time.sleep(1)\n    assert found"),
        "import asyncio as a\nasync def test_it_pays_each_bill_once():\n    await a.sleep(1)\n    assert True",
        _test("assert found == 1\n    for each in found:\n        assert each.paid"),
        _test("assert found == 1\n    if found:\n        assert found.paid"),
        _test("assert not [each for each in found if each.owed]"),
        _test("assert [each for each in found if each.owed] == []"),
        _test("assert {each.name for each in found} <= {'ann', 'bo'}"),
        "import threading\nasync def test_it_pays_each_bill_once(found):\n    assert found == 1",
        "from time import sleep\ndef test_it_pays_each_bill_once():\n    assert True",
        "clock = SystemClock()\nasync def test_it_pays_each_bill_once():\n    await clock.sleep(1)\n    assert True",
        "def test_it_works():\n    assert True",
        "def test_that_it_all_works_ok(found):\n    assert found",
        _test('assert "Credits have run" in found'),
        "async def test_it_pays_each_bill_once(found):\n    await asyncio.wait([found], timeout=2)\n    assert found",
        "async def test_it_pays_each_bill_once(found):\n    try:\n        await found\n    except TimeoutError:\n        pass\n    assert found",
    ],
)
def test_a_hollow_python_test_is_refused(body: str) -> None:
    assert _rules(list(hollow({PurePath("src/test_a.py"): body}, shown=_APP))) == ["claims"]


@pytest.mark.parametrize(
    "body",
    [
        _test("assert [each.paid for each in found] == [True]"),
        _test("assert any(each.paid for each in found)"),
        _test("for each in (1, 2):\n        assert each"),
        _test("assert len(found) > 0\n    assert [each for each in found if each.owed] == []"),
        _test("assert [each.name for each in found] == ['ann']\n    for each in found:\n        assert each.paid"),
        _test("names = ('ann', 'bo')\n    for name in [each.title() for each in names]:\n        assert name"),
        _test("with pytest.raises(ValueError):\n        found()"),
        _test("assert 'run out' in found"),
        "async def test_it_pays_each_bill_once(found):\n    await asyncio.wait_for(found, 10)\n    assert found",
        "async def test_it_pays_each_bill_once(clock):\n    await clock.sleep(1)\n    assert True",
    ],
)
def test_a_python_test_that_surely_checks_is_let_be(body: str) -> None:
    assert list(hollow({PurePath("src/test_a.py"): body}, shown=_APP)) == []


@pytest.mark.parametrize(
    ("rules", "body"),
    [
        (["claims"], 'test("it works", () => {});'),
        (["claims"], 'test.each([1])("it works", () => {});'),
        (["claims"], 'test("a Host is told why", () => { expect(says).toBe(`Your Credits have run out.`); });'),
        (["claims"], 'test("it should work correctly as expected", () => {});'),
        (["claims"], 'test("a Host is told why", () => { expect(says).toBe("Credits have run"); });'),
        ([], 'test("a Host is told why", () => { expect(says).toBe("Credits run out"); });'),
        ([], 'test("a Host is told why", () => { expect(says).toBe(something); });'),
        (["claims"], 'test("a Host is told why", () => { expect(says).toMatch(/Credits have\\. run/); });'),
        ([], 'test("a Host is told why", () => { expect(says).toMatch(/\\$\\d+ of Credits/); });'),
    ],
)
def test_a_hollow_page_test_is_refused(rules: Sequence[str], body: str) -> None:
    assert _rules(list(hollow({PurePath("phone_page/a.test.ts"): body}, shown=_APP))) == rules


@pytest.mark.parametrize(
    ("rules", "more"),
    [
        ([], {}),
        (["ports"], {"src/desk.py": "class Mock:\n    def pay(self) -> None: ..."}),
        (["ports"], {"src/desk.py": "class Quiet(Bank): ..."}),
        (["ports"], {"src/bank/fake.py": f"{_MADE_UP}\n{_MADE_UP.replace('Fake', 'Other')}"}),
        (["ports", "ports"], {"src/bank/other/fake.py": _MADE_UP}),
        (["ports"], {"src/bank/fake.py": _MADE_UP.replace("...", "self.asked.append('pay')")}),
        (["ports"], {"src/bank/fake.py": _MADE_UP.replace("...", "self.times += 1")}),
        ([], {"src/bank/fake.py": _MADE_UP.replace("...", "self.paid.append(self.cents)")}),
        (["ports"], {"src/till/fake.py": "class FakeTill:\n    def open(self) -> None: ..."}),
        (["ports"], {"src/desk.py": "def f(bank):\n    return isinstance(bank, FakeBank)"}),
        (["ports", "ports"], {"src/desk.py": "class Kind(FakeBank):\n    def pay(self) -> None: ..."}),
        (["ports"], {"src/desk.py": "def f(bank):\n    return type(bank) is WebBank"}),
        (["ports"], {"src/desk.py": "def f(bank):\n    match bank:\n        case FakeBank(): ..."}),
        ([], {"src/desk.py": "class Till:\n    def open(self) -> None: ..."}),
    ],
)
def test_a_port_has_one_adapter_and_one_fake_and_nobody_asks_which(
    rules: Sequence[str], more: Mapping[str, str]
) -> None:
    files = {PurePath(path): body for path, body in {**_BANK, **more}.items()}
    assert _rules(list(stood_in_for_twice(files))) == rules


@pytest.mark.parametrize(
    ("rules", "paths"),
    [
        (["folders"], ["src/bank/till/a.py", "src/bank/b.py"]),
        ([], ["src/bank/hooks/a.ts", "src/bank/b.ts"]),
        (["folders"], ["src/a.py", "src/utils.py"]),
        (["folders"], ["src/a.py", "src/common/b.py", "src/common/c.py"]),
        (["folders"], ["src/a.py", "src/tools.py"]),
        (["folders"], ["src/a.py", "src/bank/__init__.py", "src/bank/notes.py"]),
        ([], ["src/a.py", "src/bank/__init__.py", "src/bank/adapter.py"]),
        ([], ["src/a.py", "src/bank/__init__.py", "src/bank/notes.py", "src/bank/coins.py"]),
        ([], ["docs/one/a.md"]),
    ],
)
def test_a_folder_holds_several_things_and_says_what(rules: Sequence[str], paths: Sequence[str]) -> None:
    assert sorted(set(_rules(list(misfiled([PurePath(path) for path in paths], {}))))) == rules


def test_a_module_that_only_one_folder_uses_moves_into_it() -> None:
    graph = grimp.ImportGraph()
    for module in ("bank", "bank.till", "bank.till.coins", "bank.notes", "bank.money"):
        graph.add_module(module)
    graph.add_import(importer="bank.till.coins", imported="bank.money")
    assert list(used_further_in(graph)) == [("bank.money", "bank.till")]
    graph.add_import(importer="bank.notes", imported="bank.money")
    assert list(used_further_in(graph)) == []


@pytest.mark.parametrize(
    ("rules", "body"),
    [
        (["inputs"], "def _f(*notes: str):\n    return notes[0]"),
        (["inputs"], "def _f(*notes: str):\n    return next(iter(notes), 'none')"),
        (["inputs"], "def _f(**how: str):\n    return how.get('note', 'none')"),
        ([], "def _f(*names: str):\n    return [name for name in names]"),
        ([], "def _f(*names: str):\n    return _g(*names)"),
    ],
)
def test_an_input_that_may_be_left_out_among_any_number_is_refused(rules: Sequence[str], body: str) -> None:
    assert _rules(list(misshapes({PurePath("src/a.py"): body}, others={}, tests=[]))) == rules


_AVOIDS = (
    "**Host**:\nWho pays.\n_Avoid_: Owner (the owner runs it), Host mark\n\n**Tab**:\nWhat it costs.\n_Avoid_: Bill\n"
)


@pytest.mark.parametrize(
    ("body", "said"),
    [
        ("host_mark = 1", ["a.py:1: words: Say Host, not host mark, as GLOSSARY.md does"]),
        ("class HostMark: ...", ["a.py:1: words: Say Host, not host mark, as GLOSSARY.md does"]),
        ("the_owner = 1", []),
        ("marks_a_host = 1", []),
    ],
)
def test_a_word_the_glossary_avoids_is_refused_however_it_is_joined(body: str, said: Sequence[str]) -> None:
    found = misnamed({PurePath("a.py"): body}, glossary=_AVOIDS)
    assert [each for each in found if each.startswith("a.py")] == said


@pytest.mark.parametrize(
    ("rules", "body"),
    [
        (["words"], 'SAYS = "The bills of this evening are paid."'),
        ([], 'SAYS = "bill of day"'),
        ([], 'ASKS = "SELECT bill FROM tabs WHERE number = 1"'),
    ],
)
def test_what_people_are_told_uses_the_glossarys_words(rules: Sequence[str], body: str) -> None:
    glossary = f"{_AVOIDS}\n**Account**:\nOne.\n_Avoid_: User\n"
    found = misnamed({PurePath("src/voicewell/front_desk/a.py"): body.replace("bill", "user")}, glossary=glossary)
    assert _rules([each for each in found if each.startswith("src/")]) == rules
