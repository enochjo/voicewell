from collections.abc import Mapping, Sequence

import pytest

from lint.changed_in_one_place import changed_in_many_places
from lint.test_rules import placed, rules_of

_DESK, _SHOP, _TEST = "src/voicewell/desk.py", "src/voicewell/shop.py", "src/voicewell/test_desk.py"
_CHANGE = "class Keep:\n    voice: Voice\n    version: int | None\n"
_TAKES_OUT = "def told(answer):\n    return answer.voice if isinstance(answer, Kept) else answer\n"


def _changed_by(methods: int, *, through: str | None = None) -> str:
    begins = "class Turns:\n    def __init__(self) -> None:\n        self._said = {}\n"
    puts = "" if through is None else f"    def _put(self, each, one) -> None:\n        {through}\n"
    changes = "self._said[{}] = 1" if through is None else "self._put({}, 1)"
    asks = (f"    def a{each}(self) -> None:\n        {changes.format(each)}\n" for each in range(methods))
    return begins + puts + "".join(asks)


@pytest.mark.parametrize(
    ("rules", "files"),
    [
        (["many-hands"], {_DESK: _changed_by(5)}),
        ([], {_DESK: _changed_by(4)}),
        ([], {_TEST: _changed_by(5)}),
        (["many-hands"], {_DESK: _changed_by(5, through="self._said[each] = one")}),
        ([], {_DESK: _changed_by(4, through="self._said[each] = one")}),
        ([], {_DESK: _changed_by(5, through="self._said[each] = one\n        self._tell(each)")}),
        (
            ["changed-together"],
            {_DESK: "a = replace(s, seen=now, lost=None, to=1)\nb = replace(s, seen=now, lost=None)"},
        ),
        ([], {_DESK: "a = replace(s, seen=now, lost=None)\nb = replace(s, seen=now, lost=at)"}),
        ([], {_DESK: "a = replace(s, seen=now)\nb = replace(s, seen=now)"}),
        (["based-on"], {_DESK: _CHANGE, _SHOP: "Keep(voice, versions.get(voice.id))"}),
        (["based-on"], {_DESK: _CHANGE, _SHOP: "Keep(voice, version=kept.version)"}),
        (["based-on"], {_DESK: _CHANGE, _SHOP: "replace(change, version=kept.version)"}),
        ([], {_DESK: f"{_CHANGE}\nKeep(voice, kept.version)"}),
        ([], {_DESK: _CHANGE, _SHOP: "Keep(voice, version=None)"}),
        ([], {_DESK: _CHANGE, _TEST: "Keep(voice, kept.version)"}),
        ([], {_DESK: _CHANGE.replace(" | None", ""), _SHOP: "Keep(voice, row.version)"}),
        (["settled-twice"], {_DESK: f"class Kept: ...\n{_TAKES_OUT}", _SHOP: _TAKES_OUT}),
        ([], {_DESK: f"class Kept: ...\n{_TAKES_OUT}{_TAKES_OUT}"}),
        ([], {_DESK: _TAKES_OUT, _SHOP: _TAKES_OUT}),
    ],
)
def test_what_belongs_together_changes_in_one_place(rules: Sequence[str], files: Mapping[str, str]) -> None:
    assert rules_of(changed_in_many_places(placed(files))) == rules
