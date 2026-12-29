import ast
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from mypy.types import Instance, NoneType, Type, UnionType, get_proper_type

from lint.breach import Breach
from lint.rules import is_test
from lint.typed import TypedFile

_BLANK_WHEN: Mapping[str, str] = {
    "builtins.str": "empty",
    "builtins.int": "0",
    "builtins.float": "0",
    "builtins.bytes": "empty",
}


@dataclass(frozen=True)
class _Held:
    blank: str | None
    may_be_none: bool


def blanks_for_nothing(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        for asked in (each for node in _nodes(file) for each in _asked_if_true(node)):
            held = _blank_of(file.type_of(asked))
            blank = held.blank
            if blank is None:
                continue
            what = ast.unparse(asked)
            if held.may_be_none:
                says = f"This takes {what} for missing when it is {blank} too. Compare it with None, or with {blank}"
            elif blank == _BLANK_WHEN["builtins.str"] and isinstance(asked, ast.Attribute) and _is_ours(file, asked):
                says = f"{what} says there is none by being {blank}, and no type reminds a reader. Give it None"
            else:
                continue
            yield Breach("blanks", file.path, asked.lineno, f"{file.module}: {what}", says)


def _nodes(file: TypedFile) -> Sequence[ast.AST]:
    return () if is_test(file.path) else file.nodes


def _asked_if_true(node: ast.AST) -> Sequence[ast.expr]:
    match node:
        case ast.If(test=test) | ast.While(test=test) | ast.IfExp(test=test) | ast.Assert(test=test):
            return _parts(test)
        case ast.UnaryOp(op=ast.Not(), operand=test) | ast.Call(func=ast.Name(id="bool"), args=[test]):
            return _parts(test)
        case ast.comprehension(ifs=tests) | ast.BoolOp(values=[*tests, _]):
            return [part for test in tests for part in _parts(test)]
        case ast.Compare(left=one, ops=[ast.Eq() | ast.NotEq()], comparators=[ast.Constant(value="" | b"")]):
            return [one] if isinstance(one, ast.Attribute) else []
        case _:
            return []


def _parts(test: ast.expr) -> Sequence[ast.expr]:
    match test:
        case ast.Name() | ast.Attribute() | ast.Call():
            return [test]
        case ast.NamedExpr(value=value):
            return [value]
        case ast.BoolOp(values=[*_, last]):
            return _parts(last)
        case _:
            return []


def _blank_of(held: Type | None) -> _Held:
    if held is None:
        return _Held(None, may_be_none=False)
    found = get_proper_type(held)
    parts = [get_proper_type(each) for each in found.items] if isinstance(found, UnionType) else [found]
    blanks = [_BLANK_WHEN.get(_plain(each)) for each in parts if isinstance(each, Instance)]
    return _Held(next(filter(None, blanks), None), any(isinstance(each, NoneType) for each in parts))


def _plain(held: Instance) -> str:
    if held.type.fullname == "builtins.bool":
        return held.type.fullname
    return next((base.fullname for base in held.type.mro if base.fullname in _BLANK_WHEN), held.type.fullname)


def _is_ours(file: TypedFile, asked: ast.Attribute) -> bool:
    return any(owner.fullname.startswith("voicewell.") for owner in file.classes_of(asked.value))
