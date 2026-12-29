import ast
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from pathlib import PurePath

from lint.called import Call, Declared, inputs_of, is_a_port, is_asked_by_a_port, is_only_a_test
from lint.constants import settled
from lint.origins import given_to
from lint.rules import stands_in
from lint.typed import FUNCTIONS, Function, TypedFile

_GIVES_NO_ANSWER = frozenset({"None", "NoReturn"})
_GOES_NO_FURTHER = frozenset({"", "return", "return None", "continue"})


def always_the_same(declared: Mapping[str, Declared], calls: Mapping[str, Sequence[Call]]) -> Iterator[str]:
    for name, each in declared.items():
        if stands_in(each.path) or (each.owner is not None and is_a_port(each.owner)):
            continue
        inputs = inputs_of(each.function)
        for place, wanted in enumerate(inputs):
            given = {_given(one, wanted, place) for one in calls.get(name, ()) if not is_only_a_test(one.path)}
            if len(given) == 1 and (same := next(iter(given))) is not None:
                yield (
                    f"{each.path}:{each.function.lineno}: same-input: Every caller but a test gives {each.function.name} {same} as "
                    f"its {wanted}. Settle it inside"
                )


def _given(one: Call, wanted: str, place: int) -> str | None:
    values = [named.value for named in one.call.keywords if named.arg == wanted] or one.call.args[place : place + 1]
    given = [_as_first_set(one.file, each) for each in values]
    is_a_form = bool(given) and isinstance(given[0], ast.Dict | ast.List)
    return ast.unparse(given[0]) if given and not is_a_form and settled(one.file, given[0]) else None


def _as_first_set(file: TypedFile, value: ast.expr) -> ast.expr:
    within = next((each for each in file.around(value) if isinstance(each, FUNCTIONS)), None)
    if not isinstance(value, ast.Name) or within is None or value.id in inputs_of(within):
        return value
    stores = [node for node in ast.walk(within) if isinstance(node, ast.Name) and node.id == value.id]
    set_to = [each for step in ast.walk(within) for each in given_to(value.id, step)]
    is_set_once = sum(isinstance(node.ctx, ast.Store) for node in stores) == 1
    return set_to[0] if is_set_once and len(set_to) == 1 and not _is_drawn_from(within, set_to[0]) else value


def _is_drawn_from(within: ast.AST, value: ast.expr) -> bool:
    return any(isinstance(node, ast.For | ast.comprehension) and node.iter is value for node in ast.walk(within))


def answers_unread(
    declared: Mapping[str, Declared],
    calls: Mapping[str, Sequence[Call]],
    ports: Mapping[str, AbstractSet[str]],
) -> Iterator[str]:
    for name, each in declared.items():
        gives = each.function.returns
        if stands_in(each.path) or each.function.decorator_list or is_asked_by_a_port(each, ports):
            continue
        if gives is None or ast.unparse(gives) in _GIVES_NO_ANSWER:
            continue
        asks = [one for one in calls.get(name, ()) if not is_only_a_test(one.path)]
        if asks and all(_is_a_whole_step(one) for one in asks):
            yield (
                f"{each.path}:{each.function.lineno}: unread-answers: {each.function.name} gives back {ast.unparse(gives)}, and "
                "nobody who asks looks at it. Give back nothing, or have whoever asks do what is right by it"
            )


def _is_a_whole_step(one: Call) -> bool:
    holder = one.file.holders.get(one.call)
    return isinstance(one.file.holders.get(holder) if isinstance(holder, ast.Await) else holder, ast.Expr | None) and (
        isinstance(holder, ast.Expr | ast.Await)
    )


def missing_met_alike(files: Sequence[TypedFile], declared: Mapping[str, Declared]) -> Iterator[str]:
    met: dict[tuple[str, str], tuple[PurePath, int]] = {}
    for file in files:
        for function in file.nodes:
            if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            for name, does, line in _met_missing(file, function):
                if name not in declared or does in _GOES_NO_FURTHER:
                    continue
                first, at = met.setdefault((name, does), (file.path, line))
                if (first, at) != (file.path, line):
                    yield (
                        f"{file.path}:{line}: met-twice: {first}:{at} meets a missing {name.rpartition('.')[2]} the same "
                        "way. Settle it once, where both ask"
                    )


def _met_missing(file: TypedFile, function: Function) -> Iterator[tuple[str, str, int]]:
    asked = {kept: name for node in ast.walk(function) for kept, name in _answers_kept(file, node)}
    for node, after in _choices(function):
        for test in ast.walk(node.test):
            match test:
                case ast.Compare(
                    left=left, ops=[ast.Is() | ast.IsNot() as is_it], comparators=[ast.Constant(value=None)]
                ):
                    if_missing = isinstance(is_it, ast.Is)
                case ast.UnaryOp(op=ast.Not(), operand=left):
                    if_missing = True
                case _:
                    continue
            kept = left.target.id if isinstance(left, ast.NamedExpr) else ast.unparse(left)
            if kept in asked:
                yield asked[kept], _done_if_missing(node, after, if_missing=if_missing), node.lineno


def _choices(function: Function) -> Iterator[tuple[ast.If | ast.IfExp, Sequence[ast.stmt]]]:
    for node in ast.walk(function):
        if isinstance(node, ast.IfExp):
            yield node, ()
        for block in (block for _, block in ast.iter_fields(node) if isinstance(block, list)):
            yield from ((each, block[place:]) for place, each in enumerate(block, 1) if isinstance(each, ast.If))


def _answers_kept(file: TypedFile, node: ast.AST) -> Iterator[tuple[str, str]]:
    match node:
        case (
            ast.Assign(targets=[ast.Name(id=kept)], value=value) | ast.NamedExpr(target=ast.Name(id=kept), value=value)
        ):
            call = value.value if isinstance(value, ast.Await) else value
            if isinstance(call, ast.Call) and (name := file.named(call.func)) is not None:
                yield kept, name
        case _:
            pass


def _done_if_missing(node: ast.If | ast.IfExp, after: Sequence[ast.stmt], *, if_missing: bool) -> str:
    if isinstance(node, ast.IfExp):
        return f"return {ast.unparse(node.body if if_missing else node.orelse)}"
    if if_missing:
        return "\n".join(map(ast.unparse, node.body))
    goes_on = after if isinstance(node.body[-1], ast.Return | ast.Raise | ast.Continue) else ()
    return "\n".join(map(ast.unparse, node.orelse or goes_on))
