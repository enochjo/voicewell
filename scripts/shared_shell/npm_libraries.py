import json
import subprocess
import sys
import time
from pathlib import Path

from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.locks import tried, waiting

_ANOTHER_INSTALLS_SECONDS = 0.5


def _match() -> bool:
    record = Path("node_modules/.package-lock.json")
    if not record.exists():
        return False
    installed = json.loads(record.read_text(encoding="utf-8"))["packages"]
    wanted = json.loads(Path("package-lock.json").read_text(encoding="utf-8"))["packages"]
    return all(wanted.get(path) == entry for path, entry in installed.items()) and all(
        not path or path in installed or entry.get("optional") for path, entry in wanted.items()
    )


def _installed_in_turn(lock: Path) -> int:
    with waiting(SystemClock().machine_seconds) as waits_for:
        while True:
            with tried(lock) as my_turn:
                if my_turn:
                    return 0 if _match() else _install()
            waits_for("another command to install this checkout's libraries")
            time.sleep(_ANOTHER_INSTALLS_SECONDS)


def _install() -> int:
    command = ["npm", "ci", "--prefer-offline", "--no-audit", "--no-fund", "--loglevel=error"]
    return subprocess.run(command, stdout=sys.stderr, check=False).returncode


if __name__ == "__main__":
    sys.exit(0 if _match() else _installed_in_turn(Path(sys.argv[1])))
