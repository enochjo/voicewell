"""Checks that the Front desk's image leaves out what only the session tests and the Bench play Phones with (scripts/check).

pyproject.toml's contract keeps every deployed program from loading those modules; this holds .dockerignore to the same
list, so their files aren't in the image either. Prints each module's file .dockerignore lets in, and exits 1 if there
is any.
"""

import sys

from project_settings import MODULES_KEPT_OUT_OF_THE_IMAGE, ROOT


def image_breaches() -> list[str]:
    """Each module the contract names whose file .dockerignore doesn't leave out of the image."""
    ignored = set((ROOT / ".dockerignore").read_text().splitlines())
    files = (f"src/{module.replace('.', '/')}.py" for module in MODULES_KEPT_OUT_OF_THE_IMAGE)
    return [
        f"{file} would be in the Front desk's image: .dockerignore must leave it out, as only tests and the Bench load it"
        for file in files
        if file not in ignored
    ]


if __name__ == "__main__":
    breaches = image_breaches()
    for breach in breaches:
        print(breach)
    sys.exit(1 if breaches else 0)
