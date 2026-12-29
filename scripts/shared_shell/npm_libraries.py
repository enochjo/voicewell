import subprocess
import sys
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.locks import Mine, tried, waiting
from voicewell.shared.wire import read_answer

_ANOTHER_INSTALLS_SECONDS = 0.5


@dataclass(frozen=True)
class _Library:
    version: str | None
    resolved: str | None
    integrity: str | None
    optional: bool | None

    def is_the_same_as(self, wanted: "_Library | None") -> bool:
        return wanted is not None and (self.version, self.resolved, self.integrity) == (
            wanted.version,
            wanted.resolved,
            wanted.integrity,
        )


@dataclass(frozen=True)
class _Libraries:
    packages: Mapping[str, _Library]


def _match() -> bool:
    record = Path("node_modules/.package-lock.json")
    if not record.exists():
        return False
    installed = read_answer(record.read_text(encoding="utf-8"), _Libraries).packages
    wanted = read_answer(Path("package-lock.json").read_text(encoding="utf-8"), _Libraries).packages
    return all(entry.is_the_same_as(wanted.get(path)) for path, entry in installed.items()) and all(
        not path or path in installed or entry.optional for path, entry in wanted.items()
    )


def _installed_in_turn(lock: Path) -> int:
    with waiting(SystemClock().machine_seconds) as waits_for:
        while True:
            with tried(lock) as my_turn:
                if isinstance(my_turn, Mine):
                    return 0 if _match() else _install()
            waits_for("another command to install this checkout's libraries")
            time.sleep(_ANOTHER_INSTALLS_SECONDS)


def _install() -> int:
    command = ["npm", "ci", "--prefer-offline", "--no-audit", "--no-fund", "--loglevel=error"]
    return subprocess.run(command, stdout=sys.stderr, check=False).returncode


if __name__ == "__main__":
    sys.exit(0 if _match() else _installed_in_turn(Path(sys.argv[1])))
