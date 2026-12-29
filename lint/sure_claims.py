import ast
from collections.abc import Iterator, Sequence

from mypy.types import AnyType, Instance, NoneType, Type

from lint.breach import Breach
from lint.rules import is_test
from lint.typed import TypedFile, always, values_in


def claims_that_cant_fail(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        for claim in (node for node in file.nodes if isinstance(node, ast.Assert) and is_test(file.path)):
            for part in _parts(claim.test):
                if _always_holds(file, part):
                    says = (
                        f"{ast.unparse(part)} can't fail, whatever the app does. Say what is expected, as a person would "
                        "notice it"
                    )
                    yield Breach("claims", file.path, part.lineno, f"{file.module}: {ast.unparse(part)}", says)


def _parts(claim: ast.expr) -> Sequence[ast.expr]:
    match claim:
        case ast.BoolOp(op=ast.And(), values=values):
            return [part for value in values for part in _parts(value)]
        case _:
            return [claim]


def _always_holds(file: TypedFile, claim: ast.expr) -> bool:
    match claim:
        case ast.BoolOp(op=ast.Or(), values=values):
            return any(_always_holds(file, value) for value in values)
        case ast.Constant(value=value):
            return bool(value)
        case ast.Call(func=ast.Name(id="isinstance"), args=[held, kinds]):
            return _is_one_already(file, held, kinds=kinds)
        case ast.Compare(left=one, ops=[does], comparators=[other]):
            return _always_compares_so(file, claim, does) or _is_itself(one, other=other)
        case _:
            return always(file.type_of(claim)) is True


def _always_compares_so(file: TypedFile, claim: ast.Compare, does: ast.cmpop) -> bool:
    one, other = claim.left, claim.comparators[0]
    if isinstance(does, ast.IsNot):
        return ast.unparse(other) == "None" and _is_never_none(file.type_of(one))
    longer, shorter = (one, other) if isinstance(does, ast.GtE | ast.Gt) else (other, one)
    if isinstance(does, ast.GtE | ast.LtE):
        return _is_a_length(longer) and _most(shorter) <= 0
    return isinstance(does, ast.Gt | ast.Lt) and _is_a_length(longer) and _most(shorter) < 0


def _is_itself(one: ast.expr, *, other: ast.expr) -> bool:
    asks = any(isinstance(node, ast.Call | ast.Await) for node in ast.walk(one))
    return not asks and ast.unparse(one) == ast.unparse(other)


def _is_one_already(file: TypedFile, held: ast.expr, *, kinds: ast.expr) -> bool:
    known = file.type_of(held)
    asked = {made.fullname for made in file.classes_said(kinds)}
    asked |= {
        made.fullname for part in ast.walk(kinds) if isinstance(part, ast.expr) for made in file.classes_said(part)
    }
    values = [] if known is None else list(values_in(known))
    return bool(values) and all(
        isinstance(value, Instance) and any(base.fullname in asked for base in value.type.mro) for value in values
    )


def _is_never_none(held: Type | None) -> bool:
    if held is None:
        return False
    return not any(
        isinstance(value, AnyType | NoneType)
        or (isinstance(value, Instance) and value.type.fullname == "builtins.object")
        for value in values_in(held)
    )


def _is_a_length(held: ast.expr) -> bool:
    return isinstance(held, ast.Call) and ast.unparse(held.func) == "len"


def _most(number: ast.expr) -> float:
    match number:
        case ast.Constant(value=int() | float() as value):
            return value
        case ast.UnaryOp(op=ast.USub(), operand=ast.Constant(value=int() | float() as value)):
            return -value
        case ast.Call(func=ast.Name(id="len"), args=[ast.List(elts=[]) | ast.Tuple(elts=[]) | ast.Dict(keys=[])]):
            return 0
        case ast.Call(func=ast.Name(id="len"), args=[ast.Constant(value="" | b"")]):
            return 0
        case _:
            return float("inf")
