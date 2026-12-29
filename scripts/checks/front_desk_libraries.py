import re
import subprocess
import sys

from checkout import ROOT

_GROUP = ("--no-default-groups", "--group", "front-desk")
_PROGRAMS = "import voicewell.front_desk.main, voicewell.front_desk.command"


def _installed() -> str:
    export = ["uv", "export", "--locked", "--quiet", *_GROUP, "--no-hashes"]
    return subprocess.run(export, cwd=ROOT, check=True, stdout=subprocess.PIPE, text=True).stdout


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["no-torch"]:
            sys.exit("\n".join(re.findall(r"(?im)^torch.*", _installed())) or 0)
        case ["loads"]:
            loads = ["uv", "run", "--locked", "--quiet", "--isolated", *_GROUP, "python", "-c", _PROGRAMS]
            sys.exit(subprocess.run(loads, cwd=ROOT, check=False).returncode)
        case _:
            sys.exit("Usage: front_desk_libraries.py no-torch | loads")
