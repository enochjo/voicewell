import ast
from collections.abc import Iterator, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from pathlib import PurePath

from lint.rules import is_test
from lint.typed import AnyFunction, Function, TypedFile


@dataclass(frozen=True)
class Declared:
    path: PurePath
    function: Function
    owner: ast.ClassDef | None


@dataclass(frozen=True)
class Call:
    file: TypedFile
    call: ast.Call

    @property
    def path(self) -> PurePath:
        return self.file.path


def is_only_a_test(path: PurePath) -> bool:
    return is_test(path) and path.name != "fake.py"


def is_a_port(owner: ast.ClassDef) -> bool:
    return any(ast.unparse(base).partition("[")[0] == "Protocol" for base in owner.bases)


def members_of(owner: ast.ClassDef) -> Iterator[tuple[str, int]]:
    for node in owner.body:
        match node:
            case ast.AnnAssign(target=ast.Name(id=name)) if not name.startswith("__"):
                yield name, node.lineno
            case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) if not name.startswith("__"):
                if not any(ast.unparse(marked) == "override" for marked in node.decorator_list):
                    yield name, node.lineno
            case _:
                pass


def is_asked_by_a_port(each: Declared, ports: Mapping[str, AbstractSet[str]]) -> bool:
    offers = set[str]() if each.owner is None else {name for name, _ in members_of(each.owner)}
    return any(each.function.name in asked and asked <= offers for asked in ports.values())


def inputs_of(function: AnyFunction) -> list[str]:
    return [each.arg for each in (*function.args.args, *function.args.kwonlyargs) if each.arg not in {"self", "cls"}]
