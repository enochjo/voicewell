import ast
from collections.abc import Iterator, Sequence

from mypy.types import AnyType, CallableType, Instance, LiteralType, Overloaded, Type

from lint.breach import Breach
from lint.rules import is_test
from lint.typed import Function, TypedFile, always, functions_by_name, is_a_constant, is_yes_or_no, values_in
from lint.unions import is_a_record

_HANDED_OVER_WHOLE = frozenset({"builtins.dict", "typing.Mapping", "typing.MutableMapping"})
_PARTIAL = "functools.partial"


def flags_handed_over(files: Sequence[TypedFile]) -> Iterator[Breach]:
    functions = functions_by_name(files)
    ours = tuple({f"{file.module.partition('.')[0]}." for file in files})
    for file in files:
        if is_test(file.path) and file.path.name != "fake.py":
            continue
        for call in (node for node in file.nodes if isinstance(node, ast.Call)):
            asked = _asked(file, call)
            settled = [value for value in _given(call) if _is_settled(file, value)]
            if asked is not None and settled and _is_ours(file, asked, ours):
                told = f"{ast.unparse(asked)} is told {ast.unparse(settled[0])} here"
                says = f"{told}, so it does one of two things. Write a function for each, named for what it does"
                yield Breach("yes-or-no", file.path, call.lineno, f"{file.module}: {ast.unparse(asked)}", says)
            elif asked is not None and (function := functions.get(file.asked(asked))) is not None:
                yield from _told_which_way(file, call, asked=function)


def _told_which_way(file: TypedFile, call: ast.Call, *, asked: tuple[TypedFile, Function]) -> Iterator[Breach]:
    its_file, function = asked
    inputs = [each.arg for each in function.args.args if each.arg not in {"self", "cls"}]
    named = [(each.arg, each.value) for each in call.keywords if each.arg is not None]
    for name, value in [*zip(inputs, call.args, strict=False), *named]:
        if _is_one_word(file, value) and _turns_on(its_file, function, name):
            told = f"{function.name} is told {ast.unparse(value)} here, and does one thing or another by it"
            yield Breach(
                "yes-or-no",
                file.path,
                call.lineno,
                f"{file.module}: {function.name}",
                f"{told}. Write a function for each",
            )


def _is_one_word(file: TypedFile, value: ast.expr) -> bool:
    held = file.type_of(value)
    is_a_member = isinstance(held, Instance) and held.type.is_enum and held.last_known_value is not None
    return isinstance(value, ast.Constant) or is_a_member


def _turns_on(file: TypedFile, function: Function, name: str) -> bool:
    chosen_by = [each for node in ast.walk(function) for each in _chosen_by(file, node)]
    return any(
        isinstance(each, ast.Name) and each.id == name and _is_one_of_a_few(file.type_of(each)) for each in chosen_by
    )


def _chosen_by(file: TypedFile, node: ast.AST) -> Sequence[ast.expr]:
    if isinstance(node, ast.Match):
        return [node.subject]
    sides = [node.left, *node.comparators] if isinstance(node, ast.Compare) else []
    return sides if any(_is_one_word(file, side) for side in sides) else []


def _is_one_of_a_few(held: Type | None) -> bool:
    return held is not None and any(
        isinstance(value, LiteralType) or (isinstance(value, Instance) and value.type.is_enum)
        for value in values_in(held)
    )


def _asked(file: TypedFile, call: ast.Call) -> ast.expr | None:
    if _PARTIAL in file.full_name(call.func):
        return call.args[0] if call.args else None
    return call.func


def _given(call: ast.Call) -> list[ast.expr]:
    placed = [value for each in call.args for value in _placed_values(each)]
    return placed + [value for named in call.keywords for value in _named_values(named)]


def _named_values(named: ast.keyword) -> Sequence[ast.expr]:
    return named.value.values if named.arg is None and isinstance(named.value, ast.Dict) else [named.value]


def _placed_values(given: ast.expr) -> Sequence[ast.expr]:
    whole = given.value if isinstance(given, ast.Starred) else None
    return whole.elts if isinstance(whole, ast.Tuple | ast.List) else [given]


def _is_ours(file: TypedFile, asked: ast.expr, ours: tuple[str, ...]) -> bool:
    if isinstance(file.type_of(asked), AnyType):
        return False
    classes = file.classes_said(asked)
    if classes:
        return any(made.fullname.startswith(ours) and not is_a_record(made) for made in classes)
    name = file.asked(asked)
    if "." in name:
        return name.startswith(ours)
    held = file.type_of(asked)
    return isinstance(held, CallableType | Overloaded) and (isinstance(asked, ast.Name) or _is_kept(asked))


def _is_kept(asked: ast.expr) -> bool:
    return isinstance(asked, ast.Attribute) and isinstance(asked.value, ast.Name) and asked.value.id == "self"


def _is_settled(file: TypedFile, value: ast.expr) -> bool:
    held = file.type_of(value)
    if always(held) is not None or _holds_yes_or_no(held):
        return True
    if not is_yes_or_no(file.type_of(value)):
        return False
    names = {node.id for node in ast.walk(value) if isinstance(node, ast.Name)} - {"bool"}
    if not names and not any(isinstance(node, ast.Attribute | ast.Await) for node in ast.walk(value)):
        return True
    return isinstance(value, ast.Name) and (is_a_constant(value.id) or _is_only_set_to_one(file, value))


def _holds_yes_or_no(held: Type | None) -> bool:
    return isinstance(held, Instance) and held.type.fullname in _HANDED_OVER_WHOLE and is_yes_or_no(held.args[1])


def _is_only_set_to_one(file: TypedFile, used: ast.Name) -> bool:
    within = next(
        (outer for outer in file.around(used) if isinstance(outer, ast.FunctionDef | ast.AsyncFunctionDef)), file.tree
    )
    stores = [node for node in ast.walk(within) if isinstance(node, ast.Name | ast.arg) and _sets(node, used.id)]
    if len(stores) != 1:
        return False
    holder = file.holders.get(stores[0])
    given = holder.value if isinstance(holder, ast.Assign | ast.AnnAssign | ast.NamedExpr) else None
    return isinstance(given, ast.Constant) and isinstance(given.value, bool)


def _sets(node: ast.Name | ast.arg, name: str) -> bool:
    if isinstance(node, ast.arg):
        return node.arg == name
    return node.id == name and isinstance(node.ctx, ast.Store)
