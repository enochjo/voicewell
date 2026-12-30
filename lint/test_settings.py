from collections.abc import Sequence
from pathlib import PurePath

import pytest

from lint.files import TOP
from lint.settings import limits_raised, settings_nobody_lists, what_loosens
from lint.shell import shell_past_its_job

_STOPS = "#!/usr/bin/env bash\nset -euo pipefail\n"


@pytest.mark.parametrize(
    ("loose", "file", "text"),
    [
        (["lint.pylint.max-locals = 30"], "lint/ruff.toml", "lint.pylint.max-locals = 30"),
        (["exclude = src"], "lint/ruff.toml", 'exclude = ["src"]'),
        ([], "lint/ruff.toml", 'lint.select = ["ALL"]'),
        (["mypy.warn_unreachable = False"], "lint/mypy.ini", "[mypy]\nwarn_unreachable = False"),
        (["mypy-a.*.strict = False"], "lint/mypy.ini", "[mypy-a.*]\nstrict = False"),
        ([], "lint/mypy.ini", "[mypy]\nstrict = True"),
        (
            ["tool.pytest.ini_options.addopts = --deselect"],
            "pyproject.toml",
            '[tool.pytest.ini_options]\naddopts = ["--deselect"]',
        ),
        ([], "pyproject.toml", '[project]\nname = "voicewell"'),
        (
            ["linter.rules.complexity.noExcessiveLinesPerFunction.options.maxLines = 90"],
            "lint/biome-settings.json",
            '{"linter": {"rules": {"complexity": {"noExcessiveLinesPerFunction": {"options": {"maxLines": 90}}}}}}',
        ),
    ],
)
def test_what_lets_a_tool_off_is_told_from_what_holds_it(loose: Sequence[str], file: str, text: str) -> None:
    assert what_loosens(file, text=text) == loose


@pytest.mark.parametrize(
    ("times", "body"),
    [
        (0, f"{_STOPS}uv run --locked python scripts/a.py"),
        (1, "#!/usr/bin/env bash\nuv run ruff format src"),
        (1, f"{_STOPS}gpus list || true"),
        (1, f"{_STOPS}gpus list || :"),
        (1, f"{_STOPS}python - <<'EOF'"),
        (1, f"{_STOPS}uv run python3 -c 'print(1)'"),
        (1, f"{_STOPS}node -e 'console.log(1)'"),
        (1, f"{_STOPS}curl -s https://rest.runpod.io/v1/pods"),
        (0, f"{_STOPS}uv run --locked python -m lint.run"),
    ],
)
def test_a_script_stops_at_a_failure_and_does_one_language(times: int, body: str) -> None:
    said = [line for line in shell_past_its_job({PurePath("scripts/a"): body}) if line.startswith("scripts/a:")]
    assert [line.split(": ")[1] for line in said] == ["shell"] * times


@pytest.mark.parametrize(
    ("times", "path"),
    [(1, ".shellcheckrc"), (1, ".jscpd.json"), (1, "src/ruff.toml"), (0, "biome.json"), (0, "src/voicewell/a.py")],
)
def test_a_tools_settings_are_only_where_a_rule_reads_them(times: int, path: str) -> None:
    assert len(list(settings_nobody_lists([PurePath(path)]))) == times


def test_a_limit_never_goes_up() -> None:
    files = ("lint/rules.py", "lint/sizes.py", "lint/ruff.toml", "lint/biome-settings.json")
    texts = {file: (TOP / file).read_text() for file in files}
    assert list(limits_raised(texts)) == []
    raised = {**texts, "lint/sizes.py": texts["lint/sizes.py"].replace("_MOST_BRANCHES = 8", "_MOST_BRANCHES = 14")}
    assert len(list(limits_raised(raised))) == 1
