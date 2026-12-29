from collections.abc import Sequence
from pathlib import PurePath

import pytest

from lint.settings import what_loosens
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
