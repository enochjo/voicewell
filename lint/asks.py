import ast
import functools
from collections.abc import Mapping
from collections.abc import Set as AbstractSet

from lint.rules import stands_in
from lint.typed import Function, TypedFile, functions_by_name, is_called
from lint.unions import Classes


@functools.cache
def deployed(classes: Classes) -> Mapping[str, tuple[TypedFile, Function]]:
    named = functions_by_name(classes.files)
    return {name: (file, function) for name, (file, function) in named.items() if not stands_in(file.path)}


def asked_by(file: TypedFile, node: ast.AST) -> set[str]:
    match node:
        case ast.Call(func=asked):
            return {file.asked(asked)}
        case ast.Attribute(value=owner, attr=name) if not is_called(file, node):
            return {f"{made.fullname}.{name}" for made in file.classes_of(owner)}
        case _:
            return set()


def that_ask(classes: Classes, asked: AbstractSet[str]) -> AbstractSet[str]:
    asking, asks = asked, _asked_in_each(classes)
    while more := {name for name, named in asks.items() if name not in asking and not named.isdisjoint(asking)}:
        asking |= more
    return asking


@functools.cache
def _asked_in_each(classes: Classes) -> Mapping[str, AbstractSet[str]]:
    return {
        name: {each for node in ast.walk(function) for each in asked_by(file, node)}
        for name, (file, function) in deployed(classes).items()
        if function.name != "__init__"
    }
