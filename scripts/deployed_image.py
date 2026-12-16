"""Checks that the Front desk's image leaves out the files of what only the session tests and the Benchmark play Phones
with. Prints each such file the image would hold, and exits 1 if there is any."""

import sys

from project_settings import MODULES_KEPT_OUT_OF_THE_IMAGE, ROOT


def image_breaches() -> list[str]:
    """Each file or folder, kept out of every deployed program, that the image would still hold."""
    ignored = set((ROOT / ".dockerignore").read_text().splitlines())
    places = (_place(module) for module in MODULES_KEPT_OUT_OF_THE_IMAGE)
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
