from collections.abc import Mapping

import pytest

from lint.python_shapes import misshapes
from lint.rules import is_test
from lint.test_rules import placed, rules_of

_PORT = "class Bank(Protocol):\n    def pay(self) -> None: ..."
_FAKE = "class FakeBank:\n    def pay(self) -> None: ..."
_USED = "from bank import Bank\nfrom bank.fake import FakeBank"
_AT_ONE = "from bank.teller import Bank\nfrom bank.fake import FakeBank"
_A_BANK: Mapping[str, str] = {"src/b.py": _USED, "src/bank/__init__.py": _PORT, "src/bank/fake.py": _FAKE}
_SIZES = "type _Size = Literal['1B', '3B']"
_STATES = "class _State(Enum):\n    ON = 1\n    OFF = 2"
_A_TELLER: Mapping[str, str] = {"src/b.py": _AT_ONE, "src/bank/teller.py": _PORT, "src/bank/fake.py": _FAKE}


@pytest.mark.parametrize(
    ("rule", "files"),
    [
        ("hidden", {"src/a.py": "WAIT = 1", "src/b.py": "WAIT = 2\nfrom a import WAIT"}),
        ("hidden", {"src/a.py": "ONE, _TWO = 1, 2"}),
        ("hidden", {"src/a.py": "def joined(): ..."}),
        ("hidden", {"src/a.py": "def joined(): ...", "src/test_a.py": "from a import joined"}),
        ("hidden", {"src/bank/fake.py": "SIGNED = 'yes'"}),
        ("hidden", {"src/a.py": "class Told: ..."}),
        ("hidden", {"src/a.py": "type Told = int | str"}),
        ("hidden", {"src/a.py": "class Told: ...\ndef f() -> int:\n    return Told()", "src/b.py": "from a import f"}),
        ("fields", {"src/a.py": "_a = lambda self: {'x': self.x, 'y': self.y, 'z': self.z}"}),
        ("units", {"src/a.py": "_ANSWERS_WITHIN = 5"}),
        ("names", {"src/a.py": "_WAIT = 1", "src/b.py": "_WAIT = 1"}),
        ("inputs", {"src/a.py": "def _f(one: int | None = None): ..."}),
        ("inputs", {"src/a.py": "def _f(*, one: bool = False): ..."}),
        ("inputs", {"src/a.py": "@dataclass(frozen=True)\nclass _Told:\n    one: int = 1"}),
        ("inputs", {"src/a.py": "@dataclass(frozen=True)\nclass _Told:\n    one: list = field(default_factory=list)"}),
        ("names", {"src/a.py": "_WAIT = 1", "src/x/b.py": "_WAIT = 1"}),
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
        (
            "tables",
            {"src/a.py": _SIZES, "src/x/b.py": "_ROOM: Mapping[_Size, int] = {'1B': 1}"},
        ),
        ("tables", {"src/a.py": f"{_STATES}\n_SAYS: dict[_State, str] = {{_State.ON: 'on'}}"}),
        ("fakes", {**_A_BANK, "src/test_a.py": f"{_USED}\n{_FAKE}"}),
        ("fakes", {**_A_TELLER, "src/test_a.py": f"{_AT_ONE}\n{_FAKE}"}),
    ],
)
def test_a_python_rule_refuses_its_breach(rule: str, files: Mapping[str, str]) -> None:
    python = placed(files)
    assert rules_of(misshapes(python, others={}, tests=[path for path in python if is_test(path)])) == [rule]


def test_a_name_in_what_a_script_says_or_in_another_modules_import_is_no_use_of_it() -> None:
    script = "echo 'Under API Keys, click Create API Key'\npython -c 'from b import API'"
    python = placed({"src/a.py": "API = 'https://api.bank.com'"})
    assert rules_of(misshapes(python, others=placed({"scripts/run.sh": script}), tests=[])) == ["hidden"]


@pytest.mark.parametrize(
    ("files", "others"),
    [
        ({"src/a.py": "WAIT = 1", "src/b.py": "from a import WAIT"}, {}),
        ({"src/x/a.py": "WAIT = 1", "src/b.py": "from x import a\n_b = a.WAIT"}, {}),
        ({"src/x/command.py": "def ran(): ...", "src/test_a.py": "from x.command import ran"}, {}),
        ({"src/x/__init__.py": "WAIT = 1", "src/b.py": "import x\n_b = x.WAIT"}, {}),
        ({"src/a.py": "WAIT = 1"}, {"scripts/run.sh": "python -c 'from a import WAIT'"}),
        ({"src/x/a.py": "WAIT = 1"}, {"scripts/run.sh": "python -c 'import x.a as a; print(a.WAIT)'"}),
        ({"src/x/a.py": "def go(): ..."}, {"pyproject.toml": 'go = "x.a:go"'}),
        ({"src/a.py": "def main(): ..."}, {}),
        ({"src/a.py": "class Told: ...\ndef f() -> list[Told]: ...", "src/b.py": "from a import f"}, {}),
        (
            {
                "src/a.py": "class Told: ...\nclass Said:\n    def f(self, one: 'Told'): ...",
                "src/b.py": "from a import Said",
            },
            {},
        ),
        ({"src/a.py": "class Told: ...\n_kept = lambda text: read_any_version(text, Told)"}, {}),
        ({"src/a.py": "log = logging.getLogger(__name__)"}, {}),
        ({"src/a.py": "_a = lambda self: {'x': self.x, 'y': self.y, 'z': self.other}"}, {}),
        ({"src/a.py": "_ANSWERS_WITHIN = timedelta(seconds=5)\n_WAIT_SECONDS = 5"}, {}),
        ({"src/a.py": "_WAIT = 1", "src/x/b.py": "_WAIT = 2"}, {}),
        ({"src/a.py": "@dataclass\nclass _Told:\n    one: int = field(compare=False)"}, {}),
        (
            {"src/a.py": "@dataclass\nclass _Told:\n    one: int = 1\n_a = lambda text: read_any_version(text, _Told)"},
            {},
        ),
        ({"src/a.py": "@override\ndef _f(one: int | None = None): ..."}, {}),
        ({"src/a.py": "def _f(*, one: bool): ..."}, {}),
        ({"src/a.py": "_HostKey = NewType('HostKey', str)\ndef _f(host_key: _HostKey, key: str): ..."}, {}),
        ({"src/a.py": "_MARK = '。'"}, {}),
        ({"src/a.py": f"{_SIZES}\n_ROOM: Mapping[_Size, int] = {{'1B': 1, '3B': 3}}"}, {}),
        ({"src/a.py": f"{_SIZES}\n_ROOM: Mapping[str, int] = {{'1B': 1}}"}, {}),
        ({"src/a.py": f"{_STATES}\n_SAYS: dict[_State, str] = {{_State.ON: 'on', _State.OFF: 'off'}}"}, {}),
        ({**_A_BANK, "src/test_a.py": f"{_USED}\nclass Told: ..."}, {}),
    ],
)
def test_a_python_rule_lets_the_nearest_right_code_be(files: Mapping[str, str], others: Mapping[str, str]) -> None:
    python = placed(files)
    assert rules_of(misshapes(python, others=placed(others), tests=[path for path in python if is_test(path)])) == []
