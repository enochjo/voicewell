import ast
from collections.abc import Collection, Iterator, Sequence

from mypy.types import AnyType, CallableType, Instance, LiteralType, Overloaded, Type

from lint.breach import Breach
from lint.origins import given_to
from lint.rules import is_test
from lint.typed import FUNCTIONS, Function, TypedFile, always, functions_by_name, is_a_constant, is_yes_or_no, values_in
from lint.unions import fields_of, is_a_record

_HANDED_OVER_WHOLE = frozenset({"builtins.dict", "typing.Mapping", "typing.MutableMapping"})
_PARTIAL = "functools.partial"
_EVERY_FIELD = "every field"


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
            elif asked is not None and (name := _function_asked(file, asked, functions)) is not None:
                yield from _told_which_way(file, call, asked=functions[name])


def _function_asked(file: TypedFile, asked: ast.expr, functions: Collection[str]) -> str | None:
    name = file.asked(asked)
    return next((each for each in (name, f"{name}.__init__") if each in functions), None)


def _told_which_way(file: TypedFile, call: ast.Call, *, asked: tuple[TypedFile, Function]) -> Iterator[Breach]:
    its_file, function = asked
    inputs = [each.arg for each in function.args.args if each.arg not in {"self", "cls"}]
    named = [(each.arg, each.value) for each in call.keywords if each.arg is not None]
    for name, value in [*zip(inputs, call.args, strict=False), *named]:
        if _picks_what_it_does(file, value, name=name, asked=(its_file, function)):
            told = f"{function.name} is told {ast.unparse(value)} here, and does one thing or another by it"
            yield Breach(
                "yes-or-no",
                file.path,
                call.lineno,
                f"{file.module}: {function.name}",
                f"{told}. Write a function for each",
            )


def _picks_what_it_does(file: TypedFile, value: ast.expr, *, name: str, asked: tuple[TypedFile, Function]) -> bool:
    its_file, function = asked
    if _is_one_word(file, value) and _turns_on(its_file, function, name):
        return True
    if settled := _settled_in_a_record(file, value):
        tested = {ast.unparse(node) for test in _tests_in(function) for node in ast.walk(test)}
        return settled == {_EVERY_FIELD} or any(f"{name}.{field}" in tested for field in settled)
    written = _as_written(file, value)
    if not isinstance(written, ast.Constant) or written.value is None:
        return isinstance(value, ast.Name) and is_a_constant(value.id) and _asks_outright(function, name)
    return any(_is_about(its_file, test, name) for test in _tests_in(function))


def _as_written(file: TypedFile, value: ast.expr) -> ast.expr:
    match value:
        case ast.IfExp(body=ast.Constant() as one, orelse=ast.Constant() as other):
            return one if isinstance(one.value, str) or {one.value, other.value} == {0, 1} else value
        case ast.UnaryOp(operand=ast.Constant() as one):
            return one
        case ast.Name(id=name) if not is_a_constant(name):
            within = next((outer for outer in file.around(value) if isinstance(outer, FUNCTIONS)), None)
            given = [] if within is None else [each for node in ast.walk(within) for each in given_to(name, node)]
            return given[0] if len(given) == 1 else value
        case _:
            return value


def _settled_in_a_record(file: TypedFile, value: ast.expr) -> set[str]:
    made = _as_written(file, value)
    if not isinstance(made, ast.Call):
        return set()
    records = [each for each in file.classes_said(made.func) if is_a_record(each)]
    if not records:
        return set()
    fields = fields_of(records[0])
    given = [*zip(fields, made.args, strict=False), *((each.arg, each.value) for each in made.keywords if each.arg)]
    settled = {name for name, each in given if _is_settled(file, each) or isinstance(each, ast.Constant)}
    only_flags = bool(fields) and all(map(is_yes_or_no, fields.values()))
    return {_EVERY_FIELD} if only_flags and settled else settled


def _tests_in(function: Function) -> Iterator[ast.expr]:
    for node in ast.walk(function):
        match node:
            case ast.If(test=test) | ast.While(test=test) | ast.IfExp(test=test) | ast.Assert(test=test):
                yield test
            case ast.Match(subject=subject):
                yield subject
            case ast.comprehension(ifs=tests) | ast.BoolOp(values=[*tests, _]):
                yield from tests
            case ast.Subscript(value=ast.Dict() | ast.Tuple() | ast.List(), slice=picked):
                yield picked
            case _:
                pass


def _is_about(file: TypedFile, test: ast.expr, name: str) -> bool:
    handed_on = {
        id(given)
        for call in ast.walk(test)
        if isinstance(call, ast.Call) and file.asked(call.func).startswith("voicewell.")
        for given in (*call.args, *(named.value for named in call.keywords))
    }
    return any(isinstance(node, ast.Name) and node.id == name and id(node) not in handed_on for node in ast.walk(test))


def _asks_outright(function: Function, name: str) -> bool:
    for test in _tests_in(function):
        for node in (test, *ast.walk(test)):
            match node:
                case ast.Compare(left=ast.Name(id=asked), ops=[ast.Eq() | ast.NotEq() | ast.In()], comparators=[held]):
                    is_outright = asked == name and not any(isinstance(each, ast.Name) for each in ast.walk(held))
                case ast.Name(id=asked) | ast.UnaryOp(op=ast.Not(), operand=ast.Name(id=asked)):
                    is_outright = asked == name and node is test
                case ast.Call(func=ast.Attribute(value=ast.Name(id=asked)), args=[ast.Constant()]):
                    is_outright = asked == name
                case _:
                    is_outright = False
            if is_outright:
                return True
    return False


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
