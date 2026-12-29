import re
import shutil
import subprocess
import tomllib
from collections.abc import Mapping, Sequence

import pytest
from checkout import ROOT

from lint.between_files import PAGE

_TESTED = tomllib.loads((ROOT / "lint/page/tested.toml").read_text())
_BIN = ROOT / "node_modules/.bin"


def _planted_as(plant: Mapping[str, str]) -> str:
    return f"{PAGE}/{plant['in']}/planted_{re.sub(r'[^a-z]+', '_', plant['name'].lower())}.ts"


@pytest.fixture(scope="module")
def said(tmp_path_factory: pytest.TempPathFactory) -> Sequence[str]:
    top = tmp_path_factory.mktemp("page")
    shutil.copytree(ROOT / "phone_page/page", top / "phone_page/page")
    shutil.copy(ROOT / "tsconfig.base.json", top)
    (top / "node_modules").symlink_to(ROOT / "node_modules")
    for plant in (*_TESTED["refused"], *_TESTED["let_be"]):
        (top / _planted_as(plant)).write_text(plant["body"])
    ran = [
        subprocess.run(command, cwd=top, capture_output=True, text=True, check=False)
        for command in (
            ["node", str(ROOT / "lint/page.mjs"), str(top)],
            [f"{_BIN}/tsc", "-p", "phone_page/page", "--outDir", str(top / "types")],
            [f"{_BIN}/ast-grep", "scan", f"--config={ROOT}/lint/sgconfig.yml", "--report-style=short", "phone_page"],
        )
    ]
    assert [each.stderr for each in ran[:2]] == ["", ""]
    return [line for each in ran for line in each.stdout.splitlines()]


@pytest.mark.parametrize("plant", _TESTED["refused"], ids=lambda plant: plant["name"])
def test_a_way_round_a_rule_of_the_page_is_refused(said: Sequence[str], plant: Mapping[str, str]) -> None:
    here = [line for line in said if line.startswith(_planted_as(plant))]
    assert any(re.search(rf"\b{re.escape(plant['says'])}\b", line) for line in here), here


@pytest.mark.parametrize("plant", _TESTED["let_be"], ids=lambda plant: plant["name"])
def test_good_code_near_a_rule_of_the_page_is_let_be(said: Sequence[str], plant: Mapping[str, str]) -> None:
    assert [line for line in said if line.startswith(_planted_as(plant))] == []


def test_every_rule_of_the_page_is_seen_to_refuse() -> None:
    written = "".join(path.read_text() for path in (ROOT / "lint/page").glob("*.mjs"))
    assert set(re.findall(r'^    id: "(.+)",$', written, re.MULTILINE)) <= {each["says"] for each in _TESTED["refused"]}
