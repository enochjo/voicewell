import ast
from collections.abc import Iterator, Mapping, Sequence
from fnmatch import fnmatch
from pathlib import PurePath

from lint.breach import Breach
from lint.lasting import place_in
from lint.reached import imported_into, whole_name
from lint.rules import is_test, stands_in
from lint.typed import TypedFile, values_of
from lint.who_reaches_what import (
    DOORS,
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
    TABLE,
    TESTS_LEAVE_ALONE,
)


def reaches_outside(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file, reached, line in _reaching(files):
        may_test_so = is_test(file.path) and (
            not _is_in(reached, TESTS_LEAVE_ALONE) or _is_in(file.module, RUN_PROGRAMS)
        )
        if not may_test_so and not _jobs_of(file.module, reached=reached):
            says = (
                f"No module of ours uses {reached} yet, so nobody has said what it may do. Do it as the others do, or, if it "
                f"only works something out from what it is given, add its name to [anywhere] in {TABLE}"
                if _is_in(reached, ONLY_WORKS_THINGS_OUT)
                else f"{reached} reaches the machine, the clock, luck or the net, and that is no job of {file.module}. Ask the "
                f"module whose job it is, which {TABLE} names, or have the caller hand in what it says"
            )
            yield Breach("outside", file.path, line, f"{file.module}: {reached}", says)


def jobs_no_longer_done(files: Sequence[TypedFile]) -> Iterator[Breach]:
    done = {job for file, reached, _ in _reaching(files) for job in _jobs_of(file.module, reached=reached)}
    for home, job in JOBS.items():
        if idle := {each for each in job.reaches if (home, each) not in done} - GIVEN_TO_ALL:
            says = f"{home} no longer reaches {', '.join(sorted(idle))}, though {job.because}. Take that out"
            yield Breach("outside", PurePath(TABLE), 1, home, says)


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


def doors_opened(files: Sequence[TypedFile]) -> Iterator[Breach]:
    used = set[tuple[str, str]]()
    for file, name, line, place in _at_the_doors(files):
        by = {each for each in DOORS[name].reaches if fnmatch(place, each) or fnmatch(place, f"{each}.*")}
        used |= {(name, each) for each in by}
        if not by:
            what = name.rpartition(".")[2]
            says = f"{what} is not for {place}, as {DOORS[name].because}. {TABLE} says who may"
            yield Breach("doors", file.path, line, f"{place}: {what}", says)
    for name, door in DOORS.items():
        for idle in {each for each in door.reaches if (name, each) not in used}:
            says = f"{idle} no longer asks for {name}. Take it out"
            yield Breach("doors", PurePath(TABLE), 1, f"{name}: {idle}", says)


def _at_the_doors(files: Sequence[TypedFile]) -> Iterator[tuple[TypedFile, str, int, str]]:
    for file in files:
        if is_test(file.path) or (file.path.parts[0] == "src" and stands_in(file.path)):
            continue
        imported = imported_into(file)
        for node in values_of(file):
            place = place_in(file, node)
            for name in _names_of(file, node, imported) & DOORS.keys():
                if not name.startswith(f"{place}."):
                    yield file, name, node.lineno, place


def _names_of(file: TypedFile, node: ast.Name | ast.Attribute, imported: Mapping[str, tuple[str, int]]) -> set[str]:
    owners = file.classes_of(node.value) if isinstance(node, ast.Attribute) else []
    parts = {f"{base.fullname}.{node.attr}" for made in owners for base in made.mro if isinstance(node, ast.Attribute)}
    return {file.full_name(node), whole_name(file, node, imported) or "", *parts}
