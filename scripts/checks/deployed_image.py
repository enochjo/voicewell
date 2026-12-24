"""Checks that the Front desk's image leaves out the files of what no deployed program loads. Prints each such file the
image would hold, and exits 1 if there is any."""

import sys
import tomllib

from checkout import ROOT

# The import rule naming the modules no deployed program loads.
LEFT_OUT = "The Front desk's image can do without what no deployed program loads"


def image_breaches() -> list[str]:
    """Each file or folder no deployed program loads that the image would still hold."""
    ignored = set((ROOT / ".dockerignore").read_text().splitlines())
    contracts = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["importlinter"]["contracts"]
    (left_out,) = (contract["forbidden_modules"] for contract in contracts if contract["name"] == LEFT_OUT)
    places = (_place(module) for module in left_out)
    return [
        f"{place} would be in the Front desk's image: .dockerignore must leave it out, as no deployed program loads it"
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
