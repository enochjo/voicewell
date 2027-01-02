from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from lint.changed_in_one_place import changed_in_many_places
from lint.test_rules import broken_in, placed, rules_of
from lint.waiting import decides_and_waits

_DESK, _SHOP, _TEST = "src/voicewell/desk.py", "src/voicewell/shop.py", "src/voicewell/test_desk.py"
_CHANGE = "class Keep:\n    voice: Voice\n    version: int | None\n"
_TAKES_OUT = "def told(answer):\n    return answer.voice if isinstance(answer, Kept) else answer\n"


def _changed_by(methods: int) -> str:
    begins = "class Turns:\n    def __init__(self) -> None:\n        self._said = {}\n"
    return begins + "".join(
        f"    def a{each}(self) -> None:\n        self._said[{each}] = 1\n" for each in range(methods)
    )


@pytest.mark.parametrize(
    ("rules", "files"),
    [
        (["many-hands"], {_DESK: _changed_by(5)}),
        ([], {_DESK: _changed_by(4)}),
        ([], {_TEST: _changed_by(5)}),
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


@pytest.mark.parametrize(("rules", "kept_by"), [(["waiting"], "VoiceId"), ([], "str")])
def test_an_adapter_keeps_nothing_about_ours_while_it_waits(rules: Sequence[str], kept_by: str) -> None:
    adapter = (
        f"class Web:\n    def __init__(self) -> None:\n        self._kept: dict[{kept_by}, int] = {{}}\n"
        "    async def keep(self, voice) -> None:\n        self._kept[voice] = await ask()\n"
    )
    files = {"src/voicewell/ids.py": 'VoiceId = NewType("VoiceId", str)', "src/voicewell/desk/adapter.py": adapter}
    assert rules_of(decides_and_waits(placed(files))) == rules


@pytest.mark.parametrize(
    ("rules", "asks"),
    [
        (["asked-around"], "const a = oneShown(page) === null ? null : twoShown(page);"),
        (["asked-around"], "const a = oneShown(page).ended ? twoShown(page) : null;"),
        ([], "const a = twoShown(page);"),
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
