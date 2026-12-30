import sys
from collections.abc import Iterator, Mapping, Sequence
from pathlib import PurePath

from lint.between_files import (
    PAGE,
    addresses_kept_twice,
    given_to_nobody,
    libraries_nobody_loads,
    lines_kept_twice,
    on_the_page,
    same_names_in_a_folder,
)
from lint.claims import hollow
from lint.database_waits import waits
from lint.decision_records import misdirections
from lint.files import TOP, is_generated, is_shell, listed
from lint.folders import misfiled
from lint.glossary import GLOSSARY, misnamed
from lint.import_graph import misplaced
from lint.one_place import kept_twice
from lint.python_shapes import misshapes
from lint.rules import comments_below_the_top, is_test, refusals, stands_in
from lint.settings import limits_raised, settings_loosened, settings_nobody_lists
from lint.shell import shell_past_its_job
from lint.sizes import too_large
from lint.waiting import asks_over_and_over


def _breaches() -> Iterator[str]:
    every = listed()
    paths = [path for path in every if not is_generated(path)]
    page = _read([path for path in every if path.is_relative_to("phone_page") and path.suffix != ".png"])
    python = _read([path for path in paths if path.suffix == ".py"])
    shell = [path for path in paths if is_shell(path)]
    others = [path for path in paths if path.suffix in {".toml", ".yml"}]
    guides = [path for path in every if path.suffix == ".md" and str(path.parent) in {".", "docs/adr", "docs/agents"}]
    held = {path: (TOP / path).read_bytes() for path in paths}
    written = {path: body.decode() for path, body in held.items() if b"\0" not in body}
    for path, body in written.items():
        yield from refusals(path, body)
    yield from (*settings_loosened(), *settings_nobody_lists(every))
    yield from limits_raised({str(path): body for path, body in written.items()})
    yield from addresses_kept_twice(written)
    yield from misnamed(written, glossary=written[GLOSSARY])
    for path in filter(is_generated, every):
        yield from comments_below_the_top(path, (TOP / path).read_text())
    yield from on_the_page(page)
    yield from given_to_nobody(every, site=page)
    yield from libraries_nobody_loads(written)
    yield from (*lines_kept_twice(_read(shell)), *shell_past_its_job(_read(shell)))
    yield from misshapes(python, others=_read([*shell, *others]), tests=[path for path in python if is_test(path)])
    yield from _in_python(python)
    yield from misdirections(_read(guides), every)
    yield from misfiled(every, {path: len(body.splitlines()) for path, body in python.items()})
    yield from hollow(_tests(written), shown=_shown(written))


def _in_python(python: Mapping[PurePath, str]) -> Iterator[str]:
    yield from same_names_in_a_folder(python)
    yield from kept_twice({path: body for path, body in python.items() if not is_test(path)})
    yield from waits(python)
    yield from asks_over_and_over(python)
    yield from too_large(python)
    yield from misplaced(python)


def _tests(written: Mapping[PurePath, str]) -> dict[PurePath, str]:
    ends = (".py", ".ts")
    return {
        path: body for path, body in written.items() if is_test(path) and path.suffix in ends and path.name != "fake.py"
    }


def _shown(written: Mapping[PurePath, str]) -> dict[PurePath, str]:
    ends = {".py", ".ts", ".tsx"}
    return {
        path: body
        for path, body in written.items()
        if path.suffix in ends and path.name != "adapter.py" and (path.is_relative_to(PAGE) or not stands_in(path))
    }


def _read(paths: Sequence[PurePath]) -> dict[PurePath, str]:
    return {path: (TOP / path).read_text() for path in paths}


if __name__ == "__main__":
    breaches = list(_breaches())
    print(*breaches, sep="\n")
    sys.exit(1 if breaches else 0)
