import ast
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from mypy.types import Instance, NoneType, Type, UnionType, get_proper_type

from lint.breach import Breach
from lint.rules import is_test
from lint.typed import TypedFile, is_text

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
        for node in _nodes(file):
            if (says := _begins_blank(file, node)) is not None:
                line = getattr(node, "lineno", 1)
                yield Breach("blanks", file.path, line, f"{file.module}: {ast.unparse(node)}", says)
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


def _begins_blank(file: TypedFile, node: ast.AST) -> str | None:
    match node:
        case ast.Call(func=ast.Attribute(attr="get" | "pop"), args=[_, blank]) if _is_blank(blank) and not isinstance(
            file.holders.get(node), ast.BinOp
        ):
            return f"What is missing here becomes {ast.unparse(blank)}, as if it were known. Leave that out, and meet the None"
        case ast.BoolOp(op=ast.Or(), values=[ast.Call(func=function) as asked, *_]) if is_text(
            file.type_of(asked)
        ) and file.asked(function).startswith("voicewell."):
            return f"{ast.unparse(asked)} says there is none by being empty. Have it give None, and compare with that"
        case ast.BoolOp(op=ast.Or(), values=[first, *_, ast.Constant(value="" | 0 as value)]) if (
            value is not False and (isinstance(value, str) or not is_text(file.type_of(first)))
        ):
            return f"What is missing here becomes {value!r}, as if it were known. Meet the None where it matters"
        case ast.Compare(left=one, comparators=others) if any(map(_is_minus_one, (one, *others))):
            return (
                "-1 stands for something here, and only a reader of both sides knows what. Say it with None or a record"
            )
        case _:
            return None


def _is_blank(given: ast.expr) -> bool:
    return isinstance(given, ast.Constant) and given.value in ("", b"", 0) and not isinstance(given.value, bool)


def _is_minus_one(side: ast.expr) -> bool:
    return ast.unparse(side) == "-1"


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
