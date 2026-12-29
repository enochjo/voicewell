import ast
from collections.abc import Iterator, Sequence

from mypy.types import AnyType, CallableType, Instance, Type, get_proper_type

from lint.breach import Breach
from lint.origins import given_to
from lint.rules import stands_in
from lint.typed import FUNCTIONS, TypedFile, called, is_any

_READS_TEXT = frozenset(
    {"json.load", "json.loads", "ast.literal_eval", "yaml.safe_load", "tomllib.load", "tomllib.loads"}
)
_CLAIMS_NOTHING = "builtins.object"


def types_only_claimed(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        for node in () if stands_in(file.path) else file.nodes:
            for value, claimed in _held_as(file, node):
                if is_any(file.type_of(value)) and _claims(claimed) and _was_read(file, value, frozenset()):
                    says = (
                        f"Nothing checks that what was read is {called(claimed)}. Read it with read_any_version or read_exactly, or "
                        "convert each part, so that wrong text fails here"
                    )
                    yield Breach("claimed", file.path, value.lineno, f"{file.module}: {ast.unparse(value)}", says)


def _held_as(file: TypedFile, node: ast.AST) -> Iterator[tuple[ast.expr, Type]]:
    match node:
        case ast.AnnAssign(target=target, value=ast.expr() as value):
            held = file.type_of(target)
            if isinstance(value, ast.ListComp | ast.SetComp | ast.GeneratorExp) and isinstance(held, Instance):
                yield from ((value.elt, each) for each in held.args[:1])
            elif held is not None:
                yield value, held
        case ast.Call(func=asked, args=args, keywords=keywords):
            function = file.type_of(asked)
            if not isinstance(function, CallableType) or not _is_ours(file, asked, function):
                return
            taken = [(value, function.argument_by_position(place)) for place, value in enumerate(args)]
            taken += [(each.value, function.argument_by_name(each.arg)) for each in keywords if each.arg is not None]
            yield from ((value, formal.typ) for value, formal in taken if formal is not None)
            whole = [each.value for each in keywords if each.arg is None]
            whole += [each.value for each in args if isinstance(each, ast.Starred)]
            yield from ((value, function.ret_type) for value in whole)
        case _:
            pass


def _is_ours(file: TypedFile, asked: ast.expr, function: CallableType) -> bool:
    if function.is_type_obj():
        return function.type_object().fullname.startswith("voicewell.")
    return file.asked(asked).startswith("voicewell.")


def _claims(held: Type) -> bool:
    found = get_proper_type(held)
    if isinstance(found, Instance) and found.args:
        return _claims(found.args[-1])
    return not isinstance(found, AnyType) and not (
        isinstance(found, Instance) and found.type.fullname == _CLAIMS_NOTHING
    )


def _holds_anything(held: Type | None) -> bool:
    return isinstance(held, Instance) and held.type.fullname == "builtins.dict" and all(map(is_any, held.args))


def _was_read(file: TypedFile, value: ast.expr, met: frozenset[str]) -> bool:
    match value:
        case ast.Await(value=inner) | ast.Subscript(value=inner) | ast.NamedExpr(value=inner):
            return _was_read(file, inner, met)
        case ast.BinOp(left=one, right=other):
            return any(_was_read(file, each, met) for each in (one, other))
        case ast.Call(func=asked):
            return ast.unparse(asked) in _READS_TEXT or (isinstance(asked, ast.Attribute) and asked.attr == "json")
        case ast.Name(id=name) if name not in met:
            within = next((each for each in file.around(value) if isinstance(each, FUNCTIONS)), file.tree)
            given = [each for node in ast.walk(within) for each in given_to(name, node)]
            is_anything = _holds_anything(file.type_of(value))
            return is_anything or any(_was_read(file, each, met | {name}) for each in given)
        case _:
            return False
