import ast
import functools
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import PurePath
from typing import override

from lint.files import TOP
from lint.let_off import LET_OFF, let_off_for

_HOLDS_STEPS = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass(frozen=True)
class Breach:
    rule: str
    path: PurePath
    line: int
    about: str
    says: str

    @override
    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.rule}: {self.says}"


@dataclass(frozen=True)
class _HoldsSteps:
    name: str
    first: int
    last: int


def unless_accepted(breaches: Iterable[Breach]) -> Iterator[str]:
    said: defaultdict[str, list[Breach]] = defaultdict(list)
    for breach in dict.fromkeys(breaches):
        within = ".".join(each.name for each in _functions(breach.path) if each.first <= breach.line <= each.last)
        said[f"{breach.rule}: {breach.about}" + (f" in {within}" if within else "")].append(breach)
    met = {place if len(alike) == 1 else f"{place}, {len(alike)} times": alike for place, alike in said.items()}
    for accepted, alike in met.items():
        yield from () if accepted in let_off_for("breaches") else map(str, alike)
    for accepted in let_off_for("breaches").keys() - met.keys():
        yield f"{LET_OFF}:1: silencers: No one place, met that many times, needs `{accepted}` any more. Take it out"


@functools.cache
def _functions(path: PurePath) -> Sequence[_HoldsSteps]:
    if path.suffix != ".py":
        return []
    made = [node for node in ast.walk(ast.parse((TOP / path).read_text())) if isinstance(node, _HOLDS_STEPS)]
    return [_HoldsSteps(each.name, each.lineno, each.end_lineno or each.lineno) for each in made]
