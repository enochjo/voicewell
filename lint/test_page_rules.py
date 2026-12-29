import re
import shutil
import subprocess
import tomllib
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path, PurePath

import pytest
from checkout import ROOT

from lint.between_files import PAGE, on_the_page

_TESTED = tomllib.loads((ROOT / "lint/page/tested.toml").read_text())
_BIN = ROOT / "node_modules/.bin"

type _Plant = Mapping[str, str]


_PLANTS: Sequence[_Plant] = (*_TESTED["refused"], *_TESTED["let_be"])


def _named(plant: _Plant) -> str:
    return "planted_" + re.sub(r"[^a-z]+", "_", str(plant["name"]).lower())


def _planted_as(plant: _Plant) -> str:
    if "onto" in plant or "into" in plant:
        return f"{PAGE}/{plant.get('onto', plant.get('into'))}"
    if plant["in"] == "tests":
        return f"phone_page/{_named(plant)}.test.ts"
    return f"{PAGE}/{plant['in']}/{_named(plant)}{plant.get('ends', '.ts')}"


def _written(plant: _Plant, *, old: str) -> str:
    if "into" in plant:
        assert plant["in_place_of"] in old
        return old.replace(plant["in_place_of"], plant["body"], 1)
    return old + plant["body"]


def _is_there(plant: _Plant, line: str, *, top: Path) -> bool:
    path = _planted_as(plant)
    at = re.match(rf"{re.escape(path)}[:(](\d+)", line)
    if at is None:
        return False
    before = (top / path).read_text().partition(plant["body"])[0].count("\n")
    return before < int(at[1]) <= before + plant["body"].count("\n") + 1


@pytest.fixture(scope="module")
def said(tmp_path_factory: pytest.TempPathFactory) -> Callable[[_Plant], Sequence[str]]:
    top = tmp_path_factory.mktemp("page")
    shutil.copytree(ROOT / "phone_page", top / "phone_page")
    for settings in ("tsconfig.base.json", "tsconfig.json"):
        shutil.copy(ROOT / settings, top)
    (top / "node_modules").symlink_to(ROOT / "node_modules")
    (top / "lint").symlink_to(ROOT / "lint")
    for plant in _PLANTS:
        file = top / _planted_as(plant)
        file.write_text(_written(plant, old=file.read_text() if file.exists() else ""))
    styles = [str(path.relative_to(top)) for path in (top / PAGE).rglob("planted_*.css")]
    ran = [
        subprocess.run(command, cwd=top, capture_output=True, text=True, check=False)
        for command in (
            ["node", str(ROOT / "lint/page.mjs"), str(top)],
            [f"{_BIN}/tsc", "-p", "phone_page/page", "--outDir", str(top / "types")],
            [f"{_BIN}/ast-grep", "scan", f"--config={ROOT}/lint/sgconfig.yml", "--report-style=short", "phone_page"],
            [f"{_BIN}/stylelint", "--config=lint/stylelint.json", "--config-basedir=.", "--formatter=unix", *styles],
        )
    ]
    assert [each.stderr for each in ran[:2]] == ["", ""]
    lines = [line.removeprefix(f"{top}/") for each in ran for line in (each.stdout + each.stderr).splitlines()]
    return lambda plant: [line for line in lines if _is_there(plant, line, top=top)]


@pytest.mark.parametrize("plant", _TESTED["refused"], ids=lambda plant: plant["name"])
def test_a_way_round_a_rule_of_the_page_is_refused(said: Callable[[_Plant], Sequence[str]], plant: _Plant) -> None:
    here = said(plant)
    assert any(re.search(rf"(?<![\w-]){re.escape(plant['says'])}(?![\w-])", line) for line in here), here


@pytest.mark.parametrize("plant", _TESTED["let_be"], ids=lambda plant: plant["name"])
def test_good_code_near_a_rule_of_the_page_is_let_be(said: Callable[[_Plant], Sequence[str]], plant: _Plant) -> None:
    assert said(plant) == []


def test_every_rule_of_the_page_is_seen_to_refuse() -> None:
    written = "".join(path.read_text() for path in (ROOT / "lint/page").glob("*.mjs"))
    assert set(re.findall(r'^    id: "(.+)",$', written, re.MULTILINE)) <= {each["says"] for each in _TESTED["refused"]}


_DRAWS = 'export const Row = () => <p className="row">Hi</p>;'
_WORN = ":root { }\n  --row: 1px;\n.row { height: var(--row); }"
_OPENS = '<script type="module" src="/src/page.tsx"></script>'


@pytest.mark.parametrize(
    ("rules", "files"),
    [
        ([], {}),
        (["looks"], {"src/parts/more.css": ".row { margin: 0; }\n.gone { margin: 0; }"}),
        ([], {"src/parts/more.css": ".row-3 { margin: 0; }", "src/session/b.ts": "const a = `row-${n}`;"}),
        (
            [],
            {
                "src/parts/more.css": ".quiet-row { margin: 0; }",
                "src/session/b.ts": 'const a = [`${look}-row`, "quiet"];',
            },
        ),
        (["looks"], {"src/look/tokens.css": ":root {\n  --unused: 1px;\n}"}),
        (["files"], {"src/core/a.mts": ""}),
        (["files"], {"src/core/a.jsx": ""}),
        (["files"], {"other.html": ""}),
        (["files"], {"index.html": f"{_OPENS}<script>window.seen = true;</script>"}),
        (["files"], {"index.html": f'{_OPENS}<p onclick="go()">Hi</p>'}),
        (["files"], {"about/index.html": _OPENS}),
    ],
)
def test_the_page_is_drawn_from_files_that_tools_read_and_wears_every_style(
    rules: Sequence[str], files: Mapping[str, str]
) -> None:
    right = {"index.html": _OPENS, "src/session/a.tsx": _DRAWS, "src/look/tokens.css": _WORN}
    site = {PurePath("phone_page/page") / path: body for path, body in {**right, **files}.items()}
    assert [line.split(": ")[1] for line in on_the_page(site)] == rules
