from collections.abc import Sequence
from pathlib import Path

import pytest

from lint.test_rules import broken_in


@pytest.mark.parametrize(
    ("rules", "view"),
    [
        (["asked-around"], "const a = one(place) && two(place);"),
        (["views"], "const a = one(place) ?? two(place);"),
        (["views"], "const a = one(place).on && two(place).on === 1;"),
        (["asked-around"], "const a = waits ? null : one(place);"),
        (["asked-around"], "const a = one(place) === null ? null : two(place);"),
        ([], "const a = one(place);"),
        ([], "const a = one(place) ?? 0;"),
        ([], "const a = waits ? null : <One />;"),
    ],
)
def test_a_view_only_draws_what_the_core_answers(tmp_path: Path, rules: Sequence[str], view: str) -> None:
    body = f'import {{ one, two }} from "../core/place";\n{view}\n'
    views = tmp_path / "page/src"
    views.mkdir(parents=True)
    assert broken_in(views / "view.tsx", body, by="lint/asks_of_core.mjs") == rules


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
        (
            ["asked-around"],
            "function a() {\n  if (oneShown(page) === null) {\n    return null;\n  }\n  return twoShown(page);\n}",
        ),
        (["asked-around"], "function a() {\n  if (!oneShown(page)) return;\n  draw(twoShown(page));\n}"),
        (
            ["asked-around"],
            "function a() {\n  if (oneShown(page) === null) {\n    return null;\n  } else {\n    return twoShown(page);\n  }\n}",
        ),
        ([], "function a() {\n  if (oneShown(page) === null) {\n    return null;\n  }\n  return draw(page);\n}"),
        (
            [],
            "function a() {\n  if (oneShown(page).on) {\n    return twoShown(page);\n  } else {\n    return threeShown(page);\n  }\n}",
        ),
        (
            ["asked-around"],
            "function a() {\n  if (oneShown(page).on) {\n    return twoShown(page).on;\n  }\n  return false;\n}",
        ),
        (
            ["asked-around"],
            "function a() {\n  if (oneShown(page).on) {\n    return twoShown(page);\n  }\n  return null;\n}",
        ),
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
