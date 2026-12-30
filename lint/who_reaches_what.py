import tomllib
from collections.abc import Mapping
from dataclasses import dataclass

from lint.files import TOP
from voicewell.shared.wire import read_by_name

TABLE = "lint/who_reaches_what.toml"
_A_PROGRAM = "A_PROGRAM"
OF_THE_LANGUAGE = frozenset({"breakpoint", "compile", "eval", "exec", "input", "open", "print"})
PLAYED = ("voicewell.faked_voicewell", "voicewell.front_desk.trials")
RUN_PROGRAMS = ("voicewell.test_benchmark", "voicewell.test_front_desk")
TESTS_LEAVE_ALONE = ("socket", "subprocess")


@dataclass(frozen=True)
class _Table:
    anywhere: Mapping[str, tuple[str, ...]]
    only: Mapping[str, str]
    more: Mapping[str, str]
    jobs: Mapping[str, tuple[str, ...]]
    doors: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True)
class _Allowed:
    reaches: tuple[str, ...]
    because: str


_READ = read_by_name(tomllib.loads((TOP / TABLE).read_text()), _Table)
NAMES_ANYWHERE = tuple(
    f"{library}.{name}".rstrip(".") for library, (names, _) in _READ.anywhere.items() for name in names.split(" ")
)
OFFERED_BY = {kind: frozenset(names.split()) for kind, names in _READ.only.items()}
ONLY_WORKS_THINGS_OUT = tuple(_READ.more["works_things_out"].split())
NOT_EVEN_THERE = tuple(_READ.more["never"].split())
DRAWS_LUCK = frozenset(_READ.more["draws_luck"].split())
GIVEN_TO_ALL = frozenset(_READ.more["a_program"].split())
JOBS = {
    module: _Allowed(tuple(names.replace(_A_PROGRAM, _READ.more["a_program"]).split()), because)
    for module, (names, because) in _READ.jobs.items()
}
DOORS = {name: _Allowed(tuple(places.split()), because) for name, (places, because) in _READ.doors.items()}
REASONS = {name: why for table in (_READ.anywhere, _READ.jobs, _READ.doors) for name, (_, why) in table.items()}
