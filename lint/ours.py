import sys
from collections.abc import Iterator, Sequence
from pathlib import PurePath

from lint.between_files import (
    PAGE,
    addresses_kept_twice,
    clashes,
    lines_kept_twice,
    same_names_in_a_folder,
)
from lint.changed_in_one_place import changed_in_many_places
from lint.database_waits import waits
from lint.deciding import badly_decided
from lint.decision_records import misdirections
from lint.exact_wording import wordings_expected
from lint.files import TOP, is_generated, is_shell, listed
from lint.import_graph import misplaced
from lint.one_place import formats_written_twice, kept_twice
from lint.python_shapes import misshapes
from lint.rules import comments_below_the_top, is_test, refusals, stands_in
from lint.waiting import decides_and_waits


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
    yield from same_names_in_a_folder(python)
    yield from lines_kept_twice(_read(shell))
    yield from misshapes(python, others=_read([*shell, *others]), tests=[path for path in python if is_test(path)])
    yield from kept_twice({path: body for path, body in python.items() if not is_test(path)})
    yield from formats_written_twice(python)
    yield from waits(python)
    yield from decides_and_waits(python)
    yield from badly_decided(python)
    yield from changed_in_many_places(python)
    yield from misdirections(_read(guides), every)
    yield from misplaced(python)
    yield from wordings_expected(
        {path: body for path, body in written.items() if is_test(path) and path.name != "fake.py"},
        source={path: body for path, body in written.items() if _says_something_to_people(path)},
    )


def _says_something_to_people(path: PurePath) -> bool:
    if path.is_relative_to("phone_page/page"):
        return path.suffix in {".ts", ".tsx", ".html"}
    return path.suffix in {".py", ".html"} and not stands_in(path)


def _read(paths: Sequence[PurePath]) -> dict[PurePath, str]:
    return {path: (TOP / path).read_text() for path in paths}


if __name__ == "__main__":
    breaches = list(_breaches())
    print(*breaches, sep="\n")
    sys.exit(1 if breaches else 0)
