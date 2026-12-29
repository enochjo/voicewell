from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import PurePath
from typing import override

from lint.let_off import LET_OFF, let_off_for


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


def unless_accepted(breaches: Iterable[Breach]) -> Iterator[str]:
    met = set[str]()
    for breach in dict.fromkeys(breaches):
        accepted = f"{breach.rule}: {breach.about}"
        met.add(accepted)
        if accepted not in let_off_for("breaches"):
            yield str(breach)
    for accepted in let_off_for("breaches").keys() - met:
        yield f"{LET_OFF}:1: silencers: Nothing needs `{accepted}` any more. Take it out"
