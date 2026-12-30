import ast
from collections.abc import Iterator, Sequence

from mypy.nodes import ARG_STAR
from mypy.types import CallableType, Instance, Overloaded, TupleType, Type

from lint.breach import Breach
from lint.rules import stands_in
from lint.typed import FUNCTIONS, TypedFile, called, values_in
from lint.unions import answer_of

_OURS = "voicewell."
_ASKS_BY_ADDRESS = "voicewell.shared.web.Site."
_HOLD_WHAT_THEY_ARE_GIVEN = frozenset(
    {
        "builtins.dict",
        "builtins.list",
        "builtins.set",
        "collections.Counter",
        "collections.defaultdict",
        "collections.deque",
    }
)
_PLAIN = frozenset({"builtins.bytes", "builtins.int", "builtins.str"})


def ids_let_go(files: Sequence[TypedFile]) -> Iterator[Breach]:
    yield from _made_up(files)
    for file in files:
        for node in file.nodes:
            yield from _of_two_kinds(file, node)
            for given, wanted, name in _handed_over(file, node):
                parts = [*_parts(given), *_told_as_text(given)] if isinstance(node, ast.Call) else _parts(given)
                ids = [each for part in parts for each in ids_in(file.type_of(part))]
                if ids and not ids_in(wanted) and _holds_plain(wanted):
                    what = ids[0].type.name
                    says = f"This hands {name} a {what} as {called(wanted)}, where any other could take its place. Ask for a {what} there"
                    yield Breach("ids", file.path, given.lineno, f"{file.module}: {ast.unparse(given)}", says)


def _made_up(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        for node in () if stands_in(file.path) else file.nodes:
            made = file.classes_said(node.func) if isinstance(node, ast.Call) else []
            if isinstance(node, ast.Call) and any(each.is_newtype for each in made) and any(map(_is_blank, node.args)):
                says = f"{ast.unparse(node)} is nobody's. Say that there is none, or ask for a real one"
                yield Breach("ids", file.path, node.lineno, f"{file.module}: {ast.unparse(node)}", says)
            elif isinstance(node, ast.Call) and any(each.is_newtype for each in made):
                for other in _ids_within(file, node.args):
                    says = f"This passes off a {other.type.name} as a {made[0].name}. Hand on the {made[0].name} itself"
                    yield Breach("ids", file.path, node.lineno, f"{file.module}: {ast.unparse(node)}", says)


def _ids_within(file: TypedFile, given: Sequence[ast.expr]) -> list[Instance]:
    parts = [part for each in given for part in (*_parts(each), *_told_as_text(each))]
    return [each for part in parts for each in ids_in(file.type_of(part))]


def _of_two_kinds(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    if isinstance(node, ast.Compare):
        one, other = (
            {each.type.name for each in ids_in(file.type_of(side))} for side in (node.left, node.comparators[0])
        )
        if one and other and not one & other:
            says = f"A {min(one)} is never a {min(other)}, though both are told in the same way. Compare two of a kind"
            yield Breach("ids", file.path, node.lineno, f"{file.module}: {ast.unparse(node)}", says)


def _told_as_text(given: ast.expr) -> list[ast.expr]:
    match given:
        case ast.Call(func=ast.Name(id="str" | "int" | "repr"), args=[inner]):
            return [inner]
        case ast.Call(func=ast.Attribute(attr="format"), args=parts):
            return parts
        case ast.JoinedStr(values=parts) if not any(
            " " in str(each.value) for each in parts if isinstance(each, ast.Constant)
        ):
            return [part.value for part in parts if isinstance(part, ast.FormattedValue)]
        case _:
            return []


def _is_blank(given: ast.expr) -> bool:
    return isinstance(given, ast.UnaryOp) or (isinstance(given, ast.Constant) and not given.value)


def _handed_over(file: TypedFile, node: ast.AST) -> Iterator[tuple[ast.expr, Type, str]]:
    match node:
        case ast.Call(func=asked):
            yield from _given_to_a_function(file, node, asked)
        case ast.AnnAssign(target=ast.Name(id=name), value=ast.expr() as value):
            if (held := file.type_of(node.target)) is not None:
                yield value, held, name
        case ast.Subscript(value=held, slice=key, ctx=ast.Store()):
            for one in values_in(held_as) if (held_as := file.type_of(held)) is not None else ():
                if isinstance(one, Instance) and one.type.fullname in _HOLD_WHAT_THEY_ARE_GIVEN and len(one.args) > 1:
                    yield key, one.args[0], ast.unparse(held)
        case ast.Return(value=ast.expr() as value):
            function = next(each for each in file.around(node) if isinstance(each, FUNCTIONS))
            if (signature := file.signature(function)) is not None and not isinstance(function, ast.Lambda):
                yield value, answer_of(signature), f"whoever asks {function.name}"
        case _:
            pass


def _given_to_a_function(file: TypedFile, call: ast.Call, asked: ast.expr) -> Iterator[tuple[ast.expr, Type, str]]:
    held = file.type_of(asked)
    one = held.items[0] if isinstance(held, Overloaded) else held
    if (
        not isinstance(one, CallableType)
        or not _is_ours(file, one, asked)
        or file.asked(asked).startswith(_ASKS_BY_ADDRESS)
    ):
        return
    for place, given in enumerate(call.args):
        taken = one.argument_by_position(place)
        if isinstance(given, ast.Starred):
            return
        takes_any = one.is_var_arg and place >= one.arg_kinds.index(ARG_STAR)
        if taken is not None and not takes_any:
            yield given, taken.typ, taken.name or ast.unparse(asked)
    for named in call.keywords:
        taken = None if named.arg is None else one.argument_by_name(named.arg)
        if taken is not None:
            yield named.value, taken.typ, taken.name or ast.unparse(asked)


def _is_ours(file: TypedFile, function: CallableType, asked: ast.expr) -> bool:
    if function.is_type_obj():
        made = function.type_object()
        return made.fullname.startswith(_OURS) and not made.is_newtype
    is_kept_in = isinstance(asked, ast.Attribute) and any(
        made.fullname in _HOLD_WHAT_THEY_ARE_GIVEN for made in file.classes_of(asked.value)
    )
    return is_kept_in or file.asked(asked).startswith(_OURS) or function.definition is None


def _parts(given: ast.expr) -> list[ast.expr]:
    match given:
        case ast.List(elts=held) | ast.Tuple(elts=held) | ast.Set(elts=held):
            return [part for each in held for part in _parts(each)]
        case ast.Dict(keys=keys, values=values):
            return [part for each in (*keys, *values) if each is not None for part in _parts(each)]
        case ast.ListComp(elt=each) | ast.SetComp(elt=each) | ast.GeneratorExp(elt=each) | ast.DictComp(key=each):
            return _parts(each)
        case ast.BinOp(left=one, right=other):
            return [*_parts(one), *_parts(other)]
        case _:
            return [given]


def ids_in(held: Type | None) -> list[Instance]:
    found = list[Instance]()
    if held is None:
        return found
    for value in values_in(held):
        if isinstance(value, Instance) and value.type.is_newtype:
            found.append(value)
        elif isinstance(value, Instance) and value.args:
            found += ids_in(value.args[0])
        elif isinstance(value, TupleType):
            found += [each for item in value.items for each in ids_in(item)]
    return found


def _holds_plain(wanted: Type) -> bool:
    values = [value for value in values_in(wanted) if isinstance(value, Instance)]
    if any(value.type.is_newtype for value in values):
        return False
    return any(value.type.fullname in _PLAIN or _is_of_plain(value) for value in values)


def _is_of_plain(held: Instance) -> bool:
    parts = [[*values_in(each)] for each in held.args]
    is_a_row = len(parts) > 1 and len([each for each in parts[-1] if isinstance(each, Instance)]) > 1
    return not is_a_row and any(map(_holds_plain, held.args))
