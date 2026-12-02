"""Checks that the Front desk's image leaves out what only the session tests and the Bench play Phones with (scripts/check).

pyproject.toml's contract keeps every deployed program from loading those modules; this holds .dockerignore to the same
list, so their files aren't in the image either. Prints each module's file .dockerignore lets in, and exits 1 if there
is any.
"""

import sys

from project_settings import MODULES_KEPT_OUT_OF_THE_IMAGE, ROOT


def image_breaches() -> list[str]:
    """Each module the contract names whose file, or folder for a package, .dockerignore doesn't leave out of the
    image."""
    ignored = set((ROOT / ".dockerignore").read_text().splitlines())
    places = (_place(module) for module in MODULES_KEPT_OUT_OF_THE_IMAGE)
    return [
        f"{place} would be in the Front desk's image: .dockerignore must leave it out, as only tests and the Bench load it"
        for place in places
        if place not in ignored
    ]


def _place(module: str) -> str:
    # Where `module` lives, as .dockerignore names it: a package's folder, with its closing slash, or a module's file.
    path = f"src/{module.replace('.', '/')}"
    return f"{path}/" if (ROOT / path).is_dir() else f"{path}.py"


if __name__ == "__main__":
    breaches = image_breaches()
    for breach in breaches:
        print(breach)
    sys.exit(1 if breaches else 0)
