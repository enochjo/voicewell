import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
_SAYS_SO_WITHIN_SECONDS = 20
_STOPPED = 2
_UV = f"""#!/usr/bin/env bash
echo "$*" >>uv-was-asked
case "$*" in
  *one_at_a_time.py*) exec {sys.executable} "${{@: -2}}" ;;
  "run run-at-home") echo "It is on."; read -r ;;
esac
"""


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    (tmp_path / "bin").mkdir()
    (tmp_path / "scripts").mkdir()
    shutil.copy(_SCRIPTS / "run-at-home", tmp_path / "scripts")
    (tmp_path / "src").symlink_to(_SCRIPTS.parent / "src")
    shutil.copytree(_SCRIPTS / "shared_shell", tmp_path / "scripts/shared_shell")
    _stands_in(tmp_path, "scripts/build-phone-page", does="#!/usr/bin/env bash\n")
    return tmp_path


def _stands_in(clone: Path, name: str, *, does: str) -> None:
    (clone / name).write_text(does)
    (clone / name).chmod(0o755)


def _run_at_home(clone: Path) -> subprocess.Popen[str]:
    environment = {**os.environ, "PATH": f"{clone / 'bin'}:/usr/bin:/bin", "HOME": str(clone)}
    piped = subprocess.PIPE
    command: Sequence[Path] = [clone / "scripts/run-at-home"]
    return subprocess.Popen(command, env=environment, stdin=piped, stdout=piped, stderr=subprocess.STDOUT, text=True)


def test_when_uv_can_not_be_fetched_the_connection_is_blamed(clone: Path) -> None:
    _stands_in(clone, "bin/curl", does="#!/usr/bin/env bash\nexit 6\n")

    with _run_at_home(clone) as started:
        said, _ = started.communicate("y\n", timeout=_SAYS_SO_WITHIN_SECONDS)

    why = said.splitlines()[-1]
    assert "uv" in why
    assert "internet" in why
    assert started.returncode == _STOPPED


def test_a_second_start_says_it_is_already_running_before_it_changes_anything(clone: Path) -> None:
    _stands_in(clone, "bin/uv", does=_UV)
    with _run_at_home(clone) as first:
        assert first.stdout is not None
        assert "It is on.\n" in first.stdout
        (clone / "uv-was-asked").unlink()

        with _run_at_home(clone) as second:
            said, _ = second.communicate(timeout=_SAYS_SO_WITHIN_SECONDS)
        first.communicate("\n", timeout=_SAYS_SO_WITHIN_SECONDS)

    assert "already running" in said
    assert second.returncode == _STOPPED
    asked = (clone / "uv-was-asked").read_text().splitlines()
    assert len(asked) == 1
    assert "one_at_a_time.py" in asked[0]


def test_a_machine_that_can_not_run_voicewell_is_refused_before_anything_is_fetched(clone: Path) -> None:
    refuses = '#!/usr/bin/env bash\n[[ "$*" != *gpu_here.py* ]] || { echo "Not on this machine."; exit 1; }\n'
    _stands_in(clone, "bin/uv", does=refuses)

    with _run_at_home(clone) as started:
        said, _ = started.communicate(timeout=_SAYS_SO_WITHIN_SECONDS)

    assert said == "Not on this machine.\n"
    assert started.returncode == _STOPPED
