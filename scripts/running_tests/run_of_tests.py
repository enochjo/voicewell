import os
import re
import subprocess
import sys
from collections.abc import Generator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest
from checkout import ROOT

from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.machine_memory import AlreadyRunning, the_one_run_here
from voicewell.shared.wire import read_answer


@dataclass(frozen=True)
class _OnlyByName:
    setting: str
    refusal: str
    status: int


_ONLY_BY_NAME = read_answer(Path(__file__).with_name("only_by_name.json").read_text(), _OnlyByName)

_MEMORY_MB = re.compile(r"^MEMORY_MB = (\d+)$", re.MULTILINE)


@contextmanager
def a_run_of_tests(command: str, *, megabytes: int) -> Generator[None, None, None]:
    with ExitStack() as run:
        try:
            run.enter_context(the_one_run_here(command, SystemClock(), megabytes=megabytes))
        except AlreadyRunning as other:
            print(f"This run is refused: {other}. Wait for it to end, or stop it.", file=sys.stderr)
            sys.exit(2)
        os.environ[_ONLY_BY_NAME.setting] = "1"
        yield


def started_as() -> str:
    return " ".join([Path(sys.argv[0]).name, *sys.argv[1:]])


_run = ExitStack()


def pytest_cmdline_main() -> int | None:
    if _ONLY_BY_NAME.setting in os.environ:
        return None
    print(_ONLY_BY_NAME.refusal, file=sys.stderr)
    status: int = _ONLY_BY_NAME.status
    return status


def pytest_configure(config: pytest.Config) -> None:
    running = {Path(str(argument).split("::")[0]).resolve() for argument in config.args}
    megabytes = sum(_seam_size(test) for test in running if test.is_file())
    capturing = config.pluginmanager.getplugin("capturemanager")
    assert capturing is not None
    with capturing.global_and_fixture_disabled():
        _run.enter_context(a_run_of_tests(started_as(), megabytes=megabytes))


def _seam_size(test: Path) -> int:
    sizes = (_MEMORY_MB.search(file.read_text()) for file in (test, test.parent / "__init__.py") if file.is_file())
    return next((int(size[1]) for size in sizes if size), 0)


def pytest_unconfigure() -> None:
    _run.close()


if __name__ == "__main__":
    sized_as, *command = sys.argv[1:]
    with a_run_of_tests(" ".join(command), megabytes=_seam_size(ROOT / sized_as)):
        sys.exit(subprocess.run(command, check=False).returncode)
