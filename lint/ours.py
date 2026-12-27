import sys
from collections.abc import Iterator, Sequence
from pathlib import PurePath

from lint.between_files import (
    PAGE,
    VIEWER,
    addresses_kept_twice,
    clashes,
    lines_kept_twice,
    past_the_door,
    same_names_in_a_folder,
)
from lint.database_waits import waits
from lint.decision_records import misdirections
from lint.files import TOP, is_generated, is_shell, listed
from lint.import_graph import misplaced
from lint.python_shapes import misshapes
from lint.rules import comments_below_the_top, is_test, refusals


def _breaches() -> Iterator[str]:
    every = listed()
    paths = [path for path in every if not is_generated(path)]
    page = _read([path for path in every if path.is_relative_to(PAGE)])
    python = _read([path for path in paths if path.suffix == ".py"])
    shell = [path for path in paths if is_shell(path)]
    others = [path for path in paths if path.suffix in {".toml", ".yml"}]
    guides = [path for path in every if path.suffix == ".md" and str(path.parent) in {".", "docs/adr", "docs/agents"}]
    held = {path: (TOP / path).read_bytes() for path in paths}
    written = {path: body.decode() for path, body in held.items() if b"\0" not in body}
    for path, body in written.items():
        yield from refusals(path, body)
    yield from addresses_kept_twice(written)
    for path in filter(is_generated, every):
        yield from comments_below_the_top(path, (TOP / path).read_text())
    yield from clashes(page)
    yield from past_the_door(_read([path for path in paths if _is_code_of_the_viewer(path)]))
    yield from same_names_in_a_folder(python)
    yield from lines_kept_twice(_read(shell))
    yield from misshapes(python, others=_read([*shell, *others]), tests=[path for path in python if is_test(path)])
    yield from waits(python)
    yield from misdirections(_read(guides), every)
    yield from misplaced(python)


def _is_code_of_the_viewer(path: PurePath) -> bool:
    return path.is_relative_to(VIEWER) and path.suffix in {".ts", ".tsx"}


def _read(paths: Sequence[PurePath]) -> dict[PurePath, str]:
    return {path: (TOP / path).read_text() for path in paths}


if __name__ == "__main__":
    breaches = list(_breaches())
    print(*breaches, sep="\n")
    sys.exit(1 if breaches else 0)
