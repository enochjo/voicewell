import ast
from collections.abc import Iterator, Sequence
from pathlib import PurePath

from lint.breach import Breach
from lint.reached import imported_into, whole_name
from lint.rules import is_test
from lint.typed import TypedFile
from lint.who_reaches_what import (
    DRAWS_LUCK,
    GIVEN_TO_ALL,
    JOBS,
    NAMES_ANYWHERE,
    NOT_EVEN_THERE,
    OF_THE_LANGUAGE,
    OFFERED_BY,
    ONLY_WORKS_THINGS_OUT,
    PLAYED,
    RUN_PROGRAMS,
    TESTS_LEAVE_ALONE,
)


def reaches_outside(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file, reached, line in _reaching(files):
        may_test_so = is_test(file.path) and (
            not _is_in(reached, TESTS_LEAVE_ALONE) or _is_in(file.module, RUN_PROGRAMS)
        )
        if not may_test_so and not _jobs_of(file.module, reached=reached):
            says = (
                f"{reached} reaches the machine, the clock, luck or the net, and that is no job of {file.module}. Ask the "
                "module whose job it is, which lint/who_reaches_what.toml names, or have the caller hand in what it says"
            )
            yield Breach("outside", file.path, line, f"{file.module}: {reached}", says)


def jobs_no_longer_done(files: Sequence[TypedFile]) -> Iterator[Breach]:
    done = {job for file, reached, _ in _reaching(files) for job in _jobs_of(file.module, reached=reached)}
    for home, job in JOBS.items():
        if idle := {each for each in job.reaches if (home, each) not in done} - GIVEN_TO_ALL:
            says = f"{home} no longer reaches {', '.join(sorted(idle))}, though {job.because}. Take that out"
            yield Breach("outside", PurePath("lint/who_reaches_what.toml"), 1, home, says)


def _reaching(files: Sequence[TypedFile]) -> Iterator[tuple[TypedFile, str, int]]:
    for file in files:
        if file.path.parts[0] == "src" and file.path.name != "fake.py":
            yield from ((file, reached, line) for reached, line in _reached_in(file))


def _jobs_of(module: str, *, reached: str) -> set[tuple[str, str]]:
    return {(home, each) for home in _homes_of(module) for each in JOBS[home].reaches if _is_in(reached, (each,))}


def _homes_of(module: str) -> list[str]:
    played = [home for home in PLAYED if _is_in(module, (home,))]
    return played or [home for home in JOBS if home == module]


def _stays_inside(whole: str) -> bool:
    return _is_in(whole, NAMES_ANYWHERE) and not _is_in(whole, NOT_EVEN_THERE)


def works_something_out(whole: str) -> bool:
    return _stays_inside(whole) or _is_in(whole, ONLY_WORKS_THINGS_OUT)


def _is_in(name: str, homes: Sequence[str]) -> bool:
    return any(name == home or name.startswith(f"{home}.") for home in homes)


def _reached_in(file: TypedFile) -> Iterator[tuple[str, int]]:
    imported = imported_into(file)
    for node in (each for each in file.nodes if isinstance(each, ast.Name | ast.Attribute)):
        whole = whole_name(file, node, imported)
        if whole is not None and not _stays_inside(whole):
            yield whole, node.lineno
        if isinstance(node, ast.Attribute) and node.attr in DRAWS_LUCK:
            yield f"torch.{node.attr}", node.lineno
        if isinstance(node, ast.Attribute):
            yield from ((f"{base}.{node.attr}", node.lineno) for base in _that_offers_less(file, node))
        elif node.id in OF_THE_LANGUAGE and node.id not in imported:
            yield node.id, node.lineno


def _that_offers_less(file: TypedFile, node: ast.Attribute) -> Iterator[str]:
    bases = {base.fullname for made in file.classes_of(node.value) for base in made.mro}
    yield from (base for base in bases & OFFERED_BY.keys() if node.attr not in OFFERED_BY[base])
    yield from (base for base in bases if f"{base}.{node.attr}" in NOT_EVEN_THERE)
