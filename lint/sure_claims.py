import ast
import re
from collections.abc import Iterator, Sequence

from mypy.types import AnyType, Instance, NoneType, Type

from lint.breach import Breach
from lint.origins import given_to
from lint.rules import is_test
from lint.typed import FUNCTIONS, TypedFile, always, is_yes_or_no, values_in

_OF_TESTS = re.compile(r"\.test_|\.(?:fake|faked|played_phone)\.")
_ARITHMETIC = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)


def claims_that_cant_fail(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        for claim in (node for node in file.nodes if isinstance(node, ast.Assert) and is_test(file.path)):
            for part in _parts(claim.test):
                if (says := _why_hollow(file, part)) is not None:
                    what = ast.unparse(part)
                    yield Breach("claims", file.path, part.lineno, f"{file.module}: {what}", f"{what} {says}")


def _why_hollow(file: TypedFile, claim: ast.expr) -> str | None:
    if _always_holds(file, claim):
        return "can't fail, whatever the app does. Say what is expected, as a person would notice it"
    if not _is_a_yes_or_no(file, claim):
        return "is no yes or no, so all but a blank passes for right. Compare it with what is expected, written by hand"
    if worked_out := _worked_out_in(file, claim):
        return f"asks the code what is right, with {worked_out}. Write the answer by hand"
    if any(
        ast.unparse(node) in _set_before(file, claim) for node in ast.walk(claim) if isinstance(node, ast.Attribute)
    ):
        return "only reads back what this test set. Say what the app did with it"
    return None


def _is_a_yes_or_no(file: TypedFile, claim: ast.expr) -> bool:
    match claim:
        case (
            ast.Call(func=ast.Name(id="bool"))
            | ast.Compare(ops=[ast.NotEq()], comparators=[ast.Constant(value="" | b"" | 0)])
        ):
            return False
        case ast.Compare() | ast.BoolOp():
            return True
        case ast.UnaryOp(op=ast.Not(), operand=denied):
            return _is_a_yes_or_no(file, denied)
        case _:
            held = file.type_of(claim)
            return held is None or isinstance(held, AnyType) or is_yes_or_no(held)


def _worked_out_in(file: TypedFile, claim: ast.expr) -> str | None:
    if not isinstance(claim, ast.Compare) or not isinstance(
        claim.ops[0], ast.Eq | ast.NotEq | ast.In | ast.NotIn | ast.Is
    ):
        return None
    expected = claim.left if isinstance(claim.ops[0], ast.In | ast.NotIn) else claim.comparators[0]
    is_told_apart = isinstance(claim.ops[0], ast.In | ast.NotIn)
    named = {node.id for node in ast.walk(expected) if isinstance(node, ast.Name) and not is_told_apart}
    function = next((each for each in file.around(claim) if isinstance(each, FUNCTIONS)), file.tree)
    steps = [*file.tree.body, *ast.walk(function)]
    given = [value for name in named for step in steps for value in given_to(name, step)]
    for node in (part for each in (expected, *given) for part in ast.walk(each)):
        if isinstance(node, ast.Call) and (_is_shipped(file, node.func) or _is_a_tests_own_sum(file, node.func)):
            return ast.unparse(node)
        if isinstance(node, ast.BinOp) and isinstance(node.op, _ARITHMETIC) and _is_of_names(file, node):
            return ast.unparse(node)
    return None


def _is_shipped(file: TypedFile, asked: ast.expr) -> bool:
    name = file.asked(asked)
    return name.startswith("voicewell.") and not file.classes_said(asked) and not _OF_TESTS.search(name)


def _is_a_tests_own_sum(file: TypedFile, asked: ast.expr) -> bool:
    helpers = [each for each in file.tree.body if isinstance(each, ast.FunctionDef) and each.name == ast.unparse(asked)]
    given = [node.value for each in helpers for node in ast.walk(each) if isinstance(node, ast.Return) and node.value]
    sums = [node for each in given for node in ast.walk(each) if isinstance(node, ast.BinOp)]
    return any(isinstance(each.op, _ARITHMETIC) and _is_of_names(file, each) for each in sums)


def _is_of_names(file: TypedFile, sum_: ast.BinOp) -> bool:
    is_a_list = any(isinstance(side, ast.List | ast.Tuple | ast.JoinedStr) for side in (sum_.left, sum_.right))
    is_a_path = any(made.fullname == "pathlib.Path" for made in file.classes_of(sum_.left))
    return not is_a_list and not is_a_path and any(isinstance(node, ast.Name) for node in ast.walk(sum_))


def _set_before(file: TypedFile, claim: ast.expr) -> set[str]:
    function = next((each for each in file.around(claim) if isinstance(each, FUNCTIONS)), file.tree)
    return {
        ast.unparse(target)
        for node in ast.walk(function)
        if isinstance(node, ast.Assign) and node.lineno < claim.lineno
        for target in node.targets
        if isinstance(target, ast.Attribute)
    }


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
