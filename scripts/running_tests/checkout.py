import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SEAM_TEST = re.compile(r"(^|/)(test_[^/]*\.py|[^/]*\.test\.ts)$")


def kept_files() -> list[str]:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return sorted(path for path in set(listed.split("\0")) if path and (ROOT / path).is_file())
