from collections.abc import Mapping
from pathlib import PurePath

import pytest

from lint.shallow import shallows
from lint.typed import typed


def _placed(files: Mapping[str, str]) -> dict[PurePath, str]:
    return {PurePath(path): body for path, body in files.items()}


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

    def passes_on_by_another_name(self, cents: int) -> int:
        taken = self._vault.taken
        return taken(cents)

    def passes_on_as_a_number(self, cents: str) -> int:
        return self._vault.taken(int(cents))

    def adds_one(self, more: int) -> int:
        return self._vault.taken(more + 1)

    def kept(self, key: str, most: int, least: int) -> str:
        return key[least:most]

    def every(self) -> list[int]:
        return [self._vault.taken(1), self.adds_one(len(self.kept("c", 5, 2))), *map(self.passes_on, (2, 3)), self.passes_on_by_another_name(len(self.every())), self.passes_on(len(self.every()))]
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

class Shown:
    def __init__(self, cents: int) -> None:
        self._cents = cents

    def told(self) -> str:
        return str(self._cents)

def other(teller: Teller, more: int) -> int:
    print(Shown(more).told(), teller.passes_on_as_a_number(str(more)))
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
    assert [line.partition(". ")[0] for line in shallows(typed(_placed(_BY_TYPE)), shell="")] == [
        "src/voicewell/bank/__init__.py:11: unread: Nothing but a test asks for unread of Note",
        "src/voicewell/bank/__init__.py:16: passed-on: shows_a_hidden_file only passes its call on to bank.till.counted",
        "src/voicewell/bank/__init__.py:26: passed-on: passes_on only passes its call on to bank.Vault.taken",
        "src/voicewell/bank/__init__.py:29: passed-on: passes_on_by_another_name only passes its call on to bank.Vault.taken",
        "src/voicewell/bank/__init__.py:33: passed-on: passes_on_as_a_number only passes its call on to bank.Vault.taken",
        "src/voicewell/desk/a.py:11: shallow: Shown only holds what told needs",
        "src/voicewell/bank/__init__.py:39: same-input: Every caller but a test gives kept 5 as its most",
        "src/voicewell/desk/a.py:23: met-twice: src/voicewell/desk/a.py:6 meets a missing note the same way",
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
    assert list(shallows(typed(_placed(_RIGHT_BY_TYPE)), shell="")) == []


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
    said = shallows(typed(_placed({"src/voicewell/bank/a.py": asks})), shell="")
    assert [line.split(": ")[1] for line in said] == ["met-twice"]
