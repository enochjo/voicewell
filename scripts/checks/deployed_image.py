"""Checks that the Front desk's image leaves out the files of what only the session tests and the Benchmark play Phones
with. Prints each such file the image would hold, and exits 1 if there is any."""

import sys
import tomllib

from checkout import ROOT

# The contract naming the modules only the session tests and the Benchmark play Phones with.
KEPT_OUT = "No deployed program loads the Played table"


def image_breaches() -> list[str]:
    """Each file or folder, kept out of every deployed program, that the image would still hold."""
    ignored = set((ROOT / ".dockerignore").read_text().splitlines())
    contracts = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["importlinter"]["contracts"]
    (kept_out,) = (contract["forbidden_modules"] for contract in contracts if contract["name"] == KEPT_OUT)
    places = (_place(module) for module in kept_out)
    return [
        f"{place} would be in the Front desk's image: .dockerignore must leave it out, as only tests and the Benchmark load it"
        for place in places
        if place not in ignored
    ]


def _place(module: str) -> str:
    path = f"src/{module.replace('.', '/')}"
    return f"{path}/" if (ROOT / path).is_dir() else f"{path}.py"


if __name__ == "__main__":
    breaches = image_breaches()
    for breach in breaches:
        print(breach)
    sys.exit(1 if breaches else 0)
