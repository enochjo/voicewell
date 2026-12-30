import multiprocessing
import re
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path, PurePath

import pytest

from lint.breach import Breach, unless_accepted
from lint.by_type import breaches_by_type
from lint.catch_all import catch_alls
from lint.lasting import lasting_in
from lint.let_off import let_off_for
from lint.outside import doors_opened
from lint.typed import typed
from lint.unions import Classes
from lint.what_changes import what_changes
from lint.what_is_saved import HoldsAState, MayChange, NeverChanges, Saved

_TESTED = Path(__file__).parent / "by_type_tested"


def _read(name: str) -> dict[str, str]:
    parts = (_TESTED / f"{name}.txt").read_text().split("=== ")[1:]
    return {title: body for title, _, body in (part.partition("\n") for part in parts)}


_RIGHT, _REFUSED, _REFUSED_IN_ITS_OWN_FILE = _read("right"), _read("refused"), _read("refused_in_its_own_file")
_ALIKE_ON_PURPOSE = {"copies"}
_CONVERSATION = "src/voicewell/session/conversation.py"


_TABLES: Mapping[str, Saved] = {
    "doors": Saved(
        "id INTEGER PRIMARY KEY, door TEXT NOT NULL",
        "a door",
        HoldsAState("door", "voicewell.shop.life", {"KeptDoors.last_seen": "door ->> '$.seen' AS seen"}),
        added_in=("KeptDoors.add",),
        taken_out={"KeptDoors.forget_old": "DELETE FROM doors WHERE door ->> 'kind' = 'gone' AND id < ?"},
    ),
    "rung": Saved(
        "id INTEGER PRIMARY KEY, times INTEGER NOT NULL",
        "how often a door was rung",
        NeverChanges(),
        added_in=(),
        taken_out={},
    ),
    "visitors": Saved(
        "id INTEGER PRIMARY KEY, name TEXT NOT NULL, note TEXT NOT NULL",
        "somebody who came",
        MayChange({"name": ("person.name",)}, for_people={"note": ()}),
        added_in=("Visitors.came",),
        taken_out={"Visitors.left": "DELETE FROM visitors WHERE id = ?"},
    ),
    "rooms": Saved(
        "host INTEGER NOT NULL REFERENCES visitors ON DELETE CASCADE, room INTEGER NOT NULL",
        "who shares a room",
        NeverChanges(),
        added_in=("Visitors.shares",),
        taken_out={},
    ),
}
_LASTING = lasting_in("""
only_tells = ["voicewell.shared.clock.Clock.now"]
[leave]
"voicewell.shop.life.MayRing" = ["voicewell.shop.life", "only an open door is rung"]
[for_good]
[asked_by]
"voicewell.shop.Rings.ring" = ["voicewell.shop.Shop.visited voicewell.shop.visitors.Visitors.rings", "everyone hears it"]
""")


def _said(files: Mapping[str, str]) -> list[Breach]:
    python = {PurePath(path): body for path, body in files.items()}
    read = typed(python)
    changing = {_path(title) for title in _REFUSED if "changes" in _rules(title)}
    facts = {
        breach.about: "it is no part of what is refused here"
        for breach in what_changes(Classes(read), {})
        if str(breach.path) not in changing
    }
    return [*breaches_by_type(read, facts=facts, tables=_TABLES, lasting=_LASTING), *catch_alls(python)]


def _rules(title: str) -> set[str]:
    return {*title.partition(": ")[0].split(" and ")}


def _path(title: str) -> str:
    planted = title.partition(": ")[2]
    folder = "session" if planted.startswith("a decider") else "shop"
    return f"src/voicewell/{folder}/{re.sub(r'\W+', '_', planted)}.py"


def _asks_each_decider() -> str:
    named = [Path(_path(title)).stem for title in _REFUSED if title.startswith("deciders: a decider")]
    return "\n".join(
        f"from voicewell.session.{name} import Late as Late{number}\ndef _late{number}() -> Late{number}: return Late{number}()"
        for number, name in enumerate(named)
    )


@pytest.fixture(scope="module")
def refused() -> list[Breach]:
    planted = {_path(title): body for title, body in _REFUSED.items()}
    return _said({**_RIGHT, **planted, _CONVERSATION: _RIGHT[_CONVERSATION] + _asks_each_decider()})


def test_a_program_that_keeps_every_rule_is_let_be() -> None:
    assert list(map(str, _said(_RIGHT))) == []


@pytest.mark.parametrize("title", _REFUSED)
def test_a_breach_is_refused_where_it_stands(refused: Sequence[Breach], title: str) -> None:
    said = {breach.rule for breach in refused if str(breach.path) == _path(title)}
    assert said - _ALIKE_ON_PURPOSE == _rules(title) - _ALIKE_ON_PURPOSE
    assert said >= _rules(title)


def _said_of_each(programs: Mapping[str, Mapping[str, str]]) -> Mapping[str, Sequence[Breach]]:
    with ProcessPoolExecutor(mp_context=multiprocessing.get_context("spawn")) as each_on_its_own:
        return dict(zip(programs, each_on_its_own.map(_said, programs.values()), strict=True))


@pytest.fixture(scope="module")
def refused_in_its_own_file() -> Mapping[str, Sequence[Breach]]:
    return _said_of_each(
        {
            title: {**_RIGHT, (path := title.split(": ")[2]): f"{_RIGHT[path]}\n{body}"}
            for title, body in _REFUSED_IN_ITS_OWN_FILE.items()
        }
    )


@pytest.mark.parametrize("title", _REFUSED_IN_ITS_OWN_FILE)
def test_a_breach_in_the_module_that_may_do_the_rest_is_refused(
    refused_in_its_own_file: Mapping[str, Sequence[Breach]], title: str
) -> None:
    path, said = title.split(": ")[2], refused_in_its_own_file[title]
    assert {breach.rule for breach in said if str(breach.path) == path} - _ALIKE_ON_PURPOSE == _rules(title)


_KEPT = "src/voicewell/shop/kept.py"


_SAVED_OTHERWISE = (
    ("(written(door), number)", "(written(door).upper(), number)"),
    ("(written(door), number)", "(written(self.numbered(number)), number)"),
    ("door = ? WHERE id = ?", "door = ? WHERE id = ? AND id > 5"),
    ("happened)\n", "happened) if number > 5 else self.numbered(number)\n"),
    (
        "after(self.numbered(number), happened)",
        "after(self.numbered(number), happened if number else Pushed())",
    ),
    (
        "        door = after",
        "        if number > 5:\n            return self.numbered(number)\n        door = after",
    ),
    ('            tables.execute("UPDATE', '            if number > 5: tables.execute("UPDATE'),
    (
        '        with self._database.changing() as tables:\n            tables.execute("UPDATE',
        '        if number > 5:\n            return door\n        with self._database.changing() as tables:\n            tables.execute("UPDATE',
    ),
    ("door_saved(kept.door)", "door_saved(kept.door.replace('gone', 'open'))"),
    ("return door_saved(kept.door)", "text = f'{kept.door}'\n        return door_saved(text)"),
)


@pytest.fixture(scope="module")
def saved_otherwise() -> Mapping[str, Sequence[Breach]]:
    return _said_of_each(
        {
            otherwise: {
                **_RIGHT,
                _KEPT: _RIGHT[_KEPT].replace(as_it_is, otherwise).replace("import Door", "import Pushed, Door"),
            }
            for as_it_is, otherwise in _SAVED_OTHERWISE
        }
    )


@pytest.mark.parametrize(("as_it_is", "otherwise"), _SAVED_OTHERWISE)
def test_a_state_is_saved_and_read_just_as_its_machine_gave_it(
    saved_otherwise: Mapping[str, Sequence[Breach]], as_it_is: str, otherwise: str
) -> None:
    assert as_it_is in _RIGHT[_KEPT]
    assert "saved" in {breach.rule for breach in saved_otherwise[otherwise] if str(breach.path) == _KEPT}


@pytest.mark.parametrize(
    ("refuses", "case"),
    [
        (True, "case _:\n            return 2"),
        (True, "case other:\n            return other"),
        (True, "case 2 | _:\n            return 2"),
        (True, "case _ if one > 3:\n            return 2"),
        (True, "case object():\n            return 2"),
        (True, "case _:\n            if one:\n                return 2\n            raise ValueError"),
        (False, "case _:\n            raise ValueError"),
        (False, "case _:\n            assert_never(one)"),
        (False, "case _:\n            sys.exit('no')"),
        (False, "case 2:\n            return 2"),
    ],
)
def test_a_case_that_takes_anything_only_refuses(*, refuses: bool, case: str) -> None:
    body = f"def go(one: int) -> int:\n    match one:\n        case 1:\n            return 1\n        {case}"
    assert [breach.rule for breach in catch_alls({PurePath("src/a.py"): body})] == ["cases"] * refuses


def test_a_refusal_that_is_caught_at_once_refuses_nothing() -> None:
    body = "try:\n    match one:\n        case _:\n            raise ValueError\nexcept ValueError:\n    pass"
    assert [breach.rule for breach in catch_alls({PurePath("src/a.py"): body})] == ["cases"]


def test_a_check_of_syntax_may_pass_over_the_kinds_it_isnt_about() -> None:
    body = "match node:\n    case ast.Name():\n        pass\n    case _:\n        pass"
    assert list(catch_alls({PurePath("lint/a.py"): body})) == []


@pytest.mark.parametrize(
    ("times", "path", "body"),
    [
        (1, "scripts/checks/idle.py", "from voicewell.shared.web import Site\n_SITE = Site()"),
        (1, "src/voicewell/shop/told.py", "from voicewell.shared.web import Site\n_SITE = Site()"),
        (0, "src/voicewell/shop/adapter.py", "from voicewell.shared.web import Site\n_SITE = Site()"),
        (
            1,
            "src/voicewell/shop/told.py",
            "from starlette.routing import Route\ndef go() -> object:\n    return Route('/a')",
        ),
        (1, "src/voicewell/shop/told.py", "import httpx2\n_ASKS = httpx2.AsyncClient()"),
    ],
)
def test_a_door_opens_for_those_it_is_for(times: int, path: str, body: str) -> None:
    said = doors_opened(typed({PurePath(name): text for name, text in {**_RIGHT, path: body}.items()}))
    assert [breach.rule for breach in said if str(breach.path) == path] == ["doors"] * times


def test_an_exception_covers_one_place_once() -> None:
    accepted = next(iter(let_off_for("breaches")))
    rule, _, rest = accepted.partition(": ")
    elsewhere = Breach(rule, PurePath("src/voicewell/__init__.py"), 1, rest.partition(" in ")[0], "again")
    assert str(elsewhere) in set(unless_accepted([elsewhere]))


def test_what_stands_beside_a_machine_decides_too() -> None:
    path = "src/voicewell/shop/life/late.py"
    body = "import logging\nimport time\n\ndef seconds() -> float:\n    return time.monotonic()"
    assert "deciders" in {breach.rule for breach in _said({**_RIGHT, path: body}) if str(breach.path) == path}


def test_an_exception_nothing_needs_is_refused() -> None:
    assert any("any more. Take it out" in said for said in unless_accepted([]))


_CLAIMS: Mapping[str, bool] = {
    "isinstance(count, int)": False,
    "isinstance(found, str)": True,
    "len(rung) >= 0": False,
    "len(rung) >= len([])": False,
    "len(rung) > 0": False,
    "len(rung) == 2": True,
    "found in {'rings', 'rang'}": False,
    "count == count": False,
    "count is not None": False,
    "found is not None": False,
    "found or True": False,
    "found": False,
    "not found": False,
    "found == ringing()": False,
    "found == f'{count * 2}'": False,
    "count == len(rung) * 2 + count": False,
    "count == count_of(rung)": True,
    "bell.broken": False,
    "bool(rung)": False,
    "found != ''": False,
    "found == told_before": False,
}


def _planted_claim(number: int) -> str:
    return f"src/voicewell/test_near_{number}.py"


@pytest.fixture(scope="module")
def said_of_claims() -> list[Breach]:
    around = (
        "from voicewell.shop.fake import FakeBell\nfrom voicewell.shop.near import ringing\n"
        "def count_of(rung: list[int]) -> int: ...\n"
        "def test_rings(count: int, rung: list[int], found: str | None, bell: FakeBell) -> None:\n"
        "    bell.broken = True\n    told_before = ringing()\n    assert"
    )
    return _said({**_RIGHT, **{_planted_claim(number): f"{around} {claim}\n" for number, claim in enumerate(_CLAIMS)}})


@pytest.mark.parametrize("claim", _CLAIMS)
def test_a_claim_that_cant_fail_or_says_little_is_refused(said_of_claims: Sequence[Breach], claim: str) -> None:
    path = _planted_claim(list(_CLAIMS).index(claim))
    said = {breach.rule for breach in said_of_claims if str(breach.path) == path}
    assert said - _ALIKE_ON_PURPOSE == (set() if _CLAIMS[claim] else {"claims"})
