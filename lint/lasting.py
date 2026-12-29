import ast
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePath

from lint.breach import Breach
from lint.files import TOP
from lint.rules import stands_in
from lint.typed import FUNCTIONS, TypedFile, functions_by_name, values_of
from lint.unions import Classes
from voicewell.shared.wire import read_by_name

_TABLE = PurePath("lint/lasting.toml")
_REPLACE = "dataclasses.replace"


@dataclass(frozen=True)
class Lasting:
    leave: Mapping[str, tuple[str, ...]]
    for_good: Mapping[str, str]
    asked_by: Mapping[str, tuple[str, ...]]
    only_tells: tuple[str, ...]


def lasting_in(text: str) -> Lasting:
    return read_by_name(tomllib.loads(text), Lasting)


LASTING = lasting_in((TOP / _TABLE).read_text())


def effects_without_leave(classes: Classes, lasting: Lasting) -> Iterator[Breach]:
    for file in classes.files:
        for node in () if stands_in(file.path) else values_of(file):
            asked, call, where = file.asked(node), file.holders.get(node), place_in(file, node)
            copied = file.classes_of(call.args[0]) if isinstance(call, ast.Call) and asked == _REPLACE else []
            for made in (*file.classes_said(node), *copied):
                if (only := _only(lasting.leave.get(made.fullname), f"gives a {made.name}", where=where)) is not None:
                    says = (
                        f"{only}. Ask there for one, and do nothing where it gives None. If something new should lead to it, tell the "
                        "machine that it happened"
                    )
                    yield Breach("lasting", file.path, node.lineno, f"{where}: {ast.unparse(node)}", says)
            does = f"may ask {'.'.join(asked.split('.')[-2:])}"
            if (only := _only(lasting.asked_by.get(asked), does, where=where)) is not None:
                says = f"{only}. Tell a machine what happened, and let its state decide"
                yield Breach("lasting", file.path, node.lineno, f"{where}: {ast.unparse(node)}", says)
    yield from _unsaid(classes, lasting)


def _only(may: Sequence[str] | None, does: str, *, where: str) -> str | None:
    homes, because = (where, "") if may is None else may
    if any(f"{where}.".startswith(f"{home}.") for home in homes.split()):
        return None
    return f"Only {' and '.join(homes.split())} {does}, as {because}"


def _unsaid(classes: Classes, lasting: Lasting) -> Iterator[Breach]:
    named = {*lasting.asked_by, *lasting.only_tells}
    beside_an_adapter = {
        file.module.removesuffix(".adapter") for file in classes.files if file.path.name == "adapter.py"
    }
    for file in classes.files:
        for made in file.classes.values():
            is_a_port = made.is_protocol and (made.module_name in beside_an_adapter and not made.name.startswith("_"))
            for step in made.names if is_a_port else ():
                if f"{made.fullname}.{step}" not in named and not step.startswith("_"):
                    says = (
                        f"Nothing says who may ask {made.name}.{step}. If it changes something outside for good, name in {_TABLE} "
                        "the one that asks it, and have it take a record that only a machine gives. If it only tells something, "
                        "say so there"
                    )
                    yield Breach("lasting", file.path, made.line, f"{made.fullname}.{step}", says)


def leave_no_longer_needed(files: Sequence[TypedFile]) -> Iterator[Breach]:
    made = {each.fullname: each for file in files for each in file.classes.values()}
    there = {
        *made,
        *functions_by_name(files),
        *(f"{name}.{step}" for name, kind in made.items() for step in kind.names),
    }
    for gone in {*LASTING.leave, *LASTING.asked_by, *LASTING.only_tells} - there:
        yield Breach("lasting", _TABLE, 1, gone, f"{gone} is there no more. Take it out")


def place_in(file: TypedFile, node: ast.AST) -> str:
    around = [each for each in file.around(node) if isinstance(each, (ast.ClassDef, *FUNCTIONS))]
    return ".".join([file.module, *(each.name for each in reversed(around) if not isinstance(each, ast.Lambda))])
