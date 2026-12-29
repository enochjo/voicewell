import ast
from collections.abc import Iterator, Sequence

from lint.breach import Breach
from lint.constants import settled
from lint.origins import given_to
from lint.rules import is_test
from lint.sure_claims import is_a_length
from lint.typed import FUNCTIONS, TypedFile, values_given
from lint.unions import is_a_record

_LOG_KEPT = "caplog"


def claims_that_say_little(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in (each for each in files if is_test(each.path)):
        for claim in (node for node in file.nodes if isinstance(node, ast.Assert) and _is_in_a_test(file, node)):
            if isinstance(claim.test, ast.BoolOp) and isinstance(claim.test.op, ast.Or):
                either = ast.unparse(claim.test)
                mend = f"{either} is right for more than one answer, and the app gives one. Claim that one"
                yield Breach("claims", file.path, claim.lineno, f"{file.module}: {either}", mend)
            if (starts := _says_only_how_it_starts(claim.test)) is not None:
                yield Breach("claims", file.path, claim.lineno, f"{file.module}: {starts}", starts)
            for part in claim.test.values if isinstance(claim.test, ast.BoolOp) else [claim.test]:
                if isinstance(part, ast.Compare) and (says := _says_too_little(file, part)) is not None:
                    what = ast.unparse(part)
                    yield Breach("claims", file.path, part.lineno, f"{file.module}: {what}", f"{what} {says}")


def _says_only_how_it_starts(claim: ast.expr) -> str | None:
    match claim:
        case ast.Call(func=ast.Attribute(attr="startswith" | "endswith"), args=[ast.Constant(value=str(part))]) if (
            " " not in part
        ):
            return f"{ast.unparse(claim)} holds for almost any answer. Compare the whole with what is expected"
        case _:
            return None


def _is_in_a_test(file: TypedFile, claim: ast.stmt) -> bool:
    function = next((each for each in file.around(claim) if isinstance(each, FUNCTIONS)), None)
    return isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef) and function.name.startswith("test_")


def _says_too_little(file: TypedFile, claim: ast.Compare) -> str | None:
    match claim:
        case ast.Compare(left=one, ops=[ast.IsNot()], comparators=[ast.Constant(value=None)]):
            if not _is_looked_into_later(file, claim, asked=one):
                return (
                    "says only that there is something. Compare it with the whole of what is expected, written by hand"
                )
        case ast.Compare(left=ast.Constant(value=str(part)), ops=[ast.In()]) if not any(map(str.isalnum, part)):
            return "holds for almost any answer. Compare the whole with what is expected, written by hand"
        case ast.Compare(
            left=one,
            ops=[ast.In()],
            comparators=[ast.Set(elts=several) | ast.List(elts=several) | ast.Tuple(elts=several)],
        ):
            if len(several) > 1:
                return f"is right for {len(several)} answers, and the app gives one. Compare {ast.unparse(one)} with that one"
        case ast.Compare(left=one, ops=[ast.Gt() | ast.GtE() | ast.NotEq()]) if is_a_length(one):
            return "says only that there are some. Compare the whole list with the one expected, written by hand"
        case ast.Compare(ops=[ast.NotEq()], comparators=[ast.Constant()]):
            return "is right for every answer but one. Compare it with the answer that is right"
        case ast.Compare(left=one, comparators=[*others]) if any(_counts_log_lines(side) for side in (one, *others)):
            return "counts what the log says, which no person sees. Claim what came of it, or the words the owner reads"
        case _:
            pass
    if _is_made_here(file, claim.left) and all(
        _is_made_here(file, each) or settled(file, each) for each in claim.comparators
    ):
        return "only reads back a record that this test made. Say what the app did with it"
    return None


def _is_looked_into_later(file: TypedFile, claim: ast.expr, *, asked: ast.expr) -> bool:
    function = next(each for each in file.around(claim) if isinstance(each, FUNCTIONS))
    sought = ast.unparse(asked.target if isinstance(asked, ast.NamedExpr) else asked)
    return any(
        isinstance(node, ast.expr) and node.lineno > claim.lineno and ast.unparse(node) == sought
        for node in ast.walk(function)
    )


def _counts_log_lines(side: ast.expr) -> bool:
    match side:
        case ast.Call(func=ast.Name(id="len" | "sum"), args=[counted, *_]):
            return any(isinstance(node, ast.Name) and node.id == _LOG_KEPT for node in ast.walk(counted))
        case _:
            return False


def _is_made_here(file: TypedFile, side: ast.expr) -> bool:
    match side:
        case ast.Tuple(elts=[_, *_] as parts) | ast.List(elts=[_, *_] as parts):
            return all(_is_made_here(file, part) or settled(file, part) for part in parts)
        case ast.Attribute(value=held):
            return _is_made_here(file, held)
        case ast.Name(id=name):
            function = next(each for each in file.around(side) if isinstance(each, FUNCTIONS))
            given = [value for step in ast.walk(function) for value in given_to(name, step)]
            return bool(given) and all(isinstance(each, ast.Call) and _makes_a_record(file, each) for each in given)
        case ast.Call():
            return _makes_a_record(file, side)
        case _:
            return False


def _makes_a_record(file: TypedFile, call: ast.Call) -> bool:
    return any(map(is_a_record, file.classes_said(call.func))) and all(
        settled(file, each) for each in values_given(call)
    )
