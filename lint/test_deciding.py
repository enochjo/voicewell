from collections.abc import Mapping, Sequence

import pytest

from lint.deciding import badly_decided
from lint.test_rules import placed, rules_of

_TAPS = """
class Taps:
    def __init__(self) -> None:
        self._last = 0

    @property
    def last(self) -> int:
        return self._last

    def tapped(self) -> int:
        self._last += 1
        return self._last
"""
_LETS_IN = f"{_TAPS}\n    def let_in(self) -> None:\n        self._last = 0\n"
_HOLDS = (
    "from voicewell.desk.taps import Taps\nclass Door:\n    def __init__(self) -> None:\n        self._taps = Taps()\n"
)
_HANDED_IN = _HOLDS.replace("(self)", "(self, taps: Taps)").replace("Taps()", "taps")
_KEEPS = "class Kept:\n    def __init__(self) -> None:\n        self._open = [1]\n"
_ANSWERS = "    async def waits(self) -> None:\n        self._taps.tapped()\n        await ask()\n"
_NOTES = "    def _notes(self) -> None:\n        self._taps.last\n"


@pytest.mark.parametrize(
    ("rules", "taps", "door"),
    [
        (["told-in-parts"], _TAPS, f"{_HOLDS}{_ANSWERS}        self._taps.last"),
        (["told-in-parts"], _TAPS, f"{_HANDED_IN}{_ANSWERS}        self._taps.last"),
        (["told-in-parts"], _TAPS, f"{_HOLDS}{_ANSWERS}        taps = self._taps\n        taps.last"),
        (
            ["told-in-parts"],
            _TAPS,
            f"{_HOLDS}    async def waits(self) -> None:\n        async with self._taps.last:\n            self._taps.tapped()",
        ),
        (["told-in-parts"], _TAPS, f"{_HOLDS}{_ANSWERS}        self._notes()\n{_NOTES}"),
        ([], _TAPS, f"{_HOLDS}{_ANSWERS}{_NOTES}"),
        (
            [],
            _TAPS,
            f"{_HOLDS}    async def waits(self) -> None:\n        await ask()\n        self._notes()\n{_NOTES}        self._taps.tapped()",
        ),
        ([], _TAPS, f"{_HOLDS}{_ANSWERS}        self._taps.tapped()"),
        (
            [],
            _TAPS,
            f"{_HOLDS}{_ANSWERS}    async def looks(self) -> None:\n        self._taps.last\n        await ask()",
        ),
        (
            [],
            _TAPS,
            f"{_HOLDS}    async def waits(self) -> None:\n        self._taps.tapped()\n        self._taps.last",
        ),
        ([], _TAPS.replace("+= 1", "+ 1"), f"{_HOLDS}{_ANSWERS}        self._taps.last"),
        ([], f"{_TAPS}\n    async def rests(self) -> None: ...", f"{_HOLDS}{_ANSWERS}        self._taps.last"),
    ],
)
def test_whoever_waits_tells_what_decides_once(rules: Sequence[str], taps: str, door: str) -> None:
    code = {"src/voicewell/desk/taps.py": taps, "src/voicewell/desk/door.py": door}
    assert rules_of(badly_decided(placed(code))) == rules


@pytest.mark.parametrize(
    ("rules", "method"),
    [
        (["changes-if-read"], "def ends(self):\n        self._open.pop()\n        yield 1"),
        (
            ["changes-if-read"],
            "def ends(self):\n        yield from self.cut()\n    def cut(self):\n        return self._open.pop()",
        ),
        (
            ["changes-if-read"],
            "def ends(self):\n        yield from map(self.cut, (1, 2))\n    def cut(self, at):\n        del self._open[at]",
        ),
        (["changes-if-read"], "def ends(self):\n        return (self._open.pop() for _ in range(2))"),
        (
            ["changes-if-read"],
            "def ends(self):\n        return map(self.cut, (1, 2))\n    def cut(self, at):\n        del self._open[at]",
        ),
        ([], "def ends(self):\n        self._open.pop()\n        return (each + 1 for each in self._open)"),
        ([], "def ends(self):\n        return [self._open.pop() for _ in range(2)]"),
        ([], "def ends(self):\n        self._open.pop()\n        return [1]"),
        ([], "def ends(self):\n        yield from self._open"),
        ([], "def ends(self):\n        ended = [*self._open]\n        ended.pop()\n        yield ended"),
        (
            [],
            "def ends(self):\n        self._open.pop()\n        def each():\n            yield 1\n        return [*each()]",
        ),
        (
            [],
            "@contextmanager\n    def held(self):\n        self._open.append(1)\n        yield\n        self._open.pop()",
        ),
    ],
)
def test_what_changes_a_fact_does_so_whether_or_not_its_answer_is_read(rules: Sequence[str], method: str) -> None:
    assert rules_of(badly_decided(placed({"src/voicewell/desk/a.py": f"{_KEEPS}    {method}"}))) == rules


_PLAYS = "src/voicewell/test_desk/played/__init__.py"
_BUILDS = "from voicewell.desk.taps import Taps\n_taps = Taps()"
_WHOLE = (
    "from voicewell.desk.door import Door\nclass Desk:\n    def __init__(self) -> None:\n        self._door = Door()"
)


@pytest.mark.parametrize(
    ("rules", "files"),
    [
        (["never-played"], {}),
        (["never-played"], {"src/voicewell/desk/door.py": f"{_HANDED_IN}{_ANSWERS}"}),
        (
            ["never-played"],
            {
                "src/voicewell/desk/door.py": "from voicewell.desk.taps import Taps\nclass Door:\n    async def waits(self):\n        Taps().tapped()"
            },
        ),
        (["never-played"], {_PLAYS: _BUILDS}),
        (["never-played"], {"src/voicewell/desk/a.py": f"{_BUILDS}\n_random = default_rng(1)"}),
        (["never-played"], {_PLAYS: "from voicewell.desk.taps import Taps\n_random = default_rng(1)"}),
        (
            ["never-played"],
            {
                "src/voicewell/desk/desk.py": _WHOLE,
                _PLAYS: "from voicewell.desk.desk import Desk\n_desk, _random = Desk(), default_rng(1)",
            },
        ),
        ([], {_PLAYS: f"{_BUILDS}\n_random = np.random.default_rng(1)"}),
        ([], {_PLAYS: "from voicewell.desk.door import Door\n_door, _random = Door(), default_rng(1)"}),
        (
            [],
            {
                _PLAYS: "from voicewell.test_desk.played.play import play\n_random = default_rng(1)",
                "src/voicewell/test_desk/played/play.py": _BUILDS,
            },
        ),
        (
            [],
            {
                "src/voicewell/desk/__init__.py": "from voicewell.desk.taps import Taps",
                _PLAYS: "from voicewell.desk import Taps\n_taps, _random = Taps(), default_rng(1)",
            },
        ),
        ([], {"src/voicewell/desk/taps.py": _TAPS}),
        ([], {"src/voicewell/desk/taps.py": f"{_TAPS}\n    def _forgets(self) -> None:\n        self._last = 0"}),
        ([], {"src/voicewell/desk/door.py": _HOLDS}),
    ],
)
def test_what_others_may_tell_in_any_order_is_played_in_random_orders(
    rules: Sequence[str], files: Mapping[str, str]
) -> None:
    code = {"src/voicewell/desk/taps.py": _LETS_IN, "src/voicewell/desk/door.py": f"{_HOLDS}{_ANSWERS}"}
    assert rules_of(badly_decided(placed({**code, **files}))) == rules


_EACH_ALONE = '@pytest.mark.parametrize("seed", seeds(8, nightly=100))\ndef test_a(seed):\n    assert play(seed)'
_TOGETHER = "def test_a():\n    for seed in seeds(8, nightly=100):\n        met.add(play(seed))"


@pytest.mark.parametrize(
    ("rules", "test"),
    [
        (["never-met"], _EACH_ALONE),
        (["never-met"], _TOGETHER),
        (["never-met"], f"{_TOGETHER}\n        assert met"),
        (["never-met"], f"{_TOGETHER}\n    assert met"),
        (["never-met"], f"{_TOGETHER}\n    assert len(met) > 3"),
        (["never-met"], f"{_TOGETHER}\n    assert len(met) == 8"),
        (["never-met"], f"{_TOGETHER}\n    assert 1 == 1"),
        (["never-met"], f"{_TOGETHER}\n    assert other == EVERYTHING"),
        (
            ["never-met"],
            "def test_a():\n    assert met == set()\n    for seed in seeds(8, nightly=100):\n        met.add(play(seed))",
        ),
        (["never-met"], f"async {_TOGETHER}"),
        (["never-met"], "_SEEDS = seeds(8, nightly=100)\ndef test_a():\n    for seed in _SEEDS:\n        play(seed)"),
        ([], f"{_TOGETHER}\n    assert met == EVERYTHING"),
        ([], "def test_a():\n    tried = random_orders(seeds=seeds(8, nightly=100))\n    assert tried == EVERYTHING"),
        ([], f"async {_TOGETHER}\n    assert met == EVERYTHING"),
        ([], "def test_a():\n    assert met_in(seeds(8, nightly=100), play) == EVERYTHING"),
        ([], f"{_TOGETHER}\n    assert {{each for each in met if each}} == EVERYTHING"),
        ([], "def test_a():\n    play(1)"),
    ],
)
def test_random_orders_say_what_they_met(rules: Sequence[str], test: str) -> None:
    assert rules_of(badly_decided(placed({"src/voicewell/test_desk/test_a.py": test}))) == rules
