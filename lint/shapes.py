import ast
from collections.abc import Iterator, Mapping, Sequence

from mypy.nodes import TypeInfo
from mypy.types import Instance, Type

from lint.breach import Breach
from lint.origins import given_to
from lint.rules import is_test
from lint.typed import FUNCTIONS, TypedFile, called, everything_in, holds_changeable, values_in
from lint.unions import fields_of, is_a_record

_FEWEST_PARTS = 2
_HOLDS_BY_NAME = "typing.Mapping"


def nameless_shapes(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in (each for each in files if not is_test(each.path)):
        for node in file.nodes:
            yield from _nameless(file, node)
            yield from _placed_side_by_side(file, node)
            yield from _kept_by_text(file, node)
        yield from _may_change(file)


def _nameless(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    match node:
        case ast.Subscript(value=ast.Name(id="tuple"), slice=ast.Tuple(elts=parts)) if len(
            parts
        ) >= _FEWEST_PARTS and "..." not in map(ast.unparse, parts):
            what = ast.unparse(node)
            says = (
                f"Only the order says which part of {what} is which, so two can be swapped. Write a frozen record whose fields "
                "are named, and hold or give back that"
            )
            yield Breach("shapes", file.path, node.lineno, f"{file.module}: {what}", says)
        case _:
            pass


def _placed_side_by_side(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    if not isinstance(node, ast.Call) or len(node.args) < _FEWEST_PARTS:
        return
    for made in (each for each in file.classes_said(node.func) if is_a_record(each)):
        fields = list(fields_of(made).items())
        for place, given in enumerate(node.args[: len(fields)]):
            name, held = fields[place]
            alike = [other for other, kind in fields[:place] if str(kind) == str(held)]
            if alike and not isinstance(given, ast.Starred):
                says = (
                    f"{name} of {made.name} is a {called(held)} as {alike[0]} is, so the two could be swapped here and nothing "
                    f"would say so. Write {name}= before it"
                )
                yield Breach("shapes", file.path, given.lineno, f"{file.module}: {made.name}", says)
                return


def _kept_by_text(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    match node:
        case ast.Subscript(value=held, slice=ast.Constant(value=str(name))) if name[:1].isalpha() and _is_by_name(
            file, held
        ):
            says = (
                f"{name!r} is one of a few names that this always holds, and a wrong one is met only as it runs. Write a frozen "
                "record with a field for each, or name each key with Literal"
            )
            yield Breach("shapes", file.path, node.lineno, f"{file.module}: {ast.unparse(node)}", says)
        case ast.Subscript(value=ast.Name(id=name), slice=ast.Constant(value=int() as place)) if _is_a_row_of_parts(
            file, node, name
        ):
            says = (
                f"Only its place says what {name}[{place}] is, so two can be swapped. Give each a name of its own, or write a "
                "frozen record"
            )
            yield Breach("shapes", file.path, node.lineno, f"{file.module}: {ast.unparse(node)}", says)
        case ast.Assign(targets=[ast.Tuple(elts=[_, _, *_])], value=ast.Call(func=asked) as given) if file.asked(
            asked
        ).startswith("voicewell.") and _gives_a_row(file, given):
            says = (
                f"Only the order says which part of what {ast.unparse(asked)} gives is which. Have it give back a record whose "
                "fields are named"
            )
            yield Breach("shapes", file.path, node.lineno, f"{file.module}: {ast.unparse(asked)}", says)
        case ast.Return(value=ast.Dict(keys=[_, _, *_] as keys)) if all(map(_is_text, keys)):
            says = "Whoever is given this must know each name it holds by heart. Give back a frozen record with a field for each"
            function = next(each for each in file.around(node) if isinstance(each, FUNCTIONS))
            within = "" if isinstance(function, ast.Lambda) else function.name
            yield Breach("shapes", file.path, node.lineno, f"{file.module}: {within}", says)
        case _:
            pass


def _is_a_row_of_parts(file: TypedFile, node: ast.AST, name: str) -> bool:
    within = next((each for each in file.around(node) if isinstance(each, FUNCTIONS)), None)
    given = [] if within is None else [value for step in ast.walk(within) for value in given_to(name, step)]
    return len(given) == 1 and isinstance(given[0], ast.List | ast.Tuple) and len(given[0].elts) >= _FEWEST_PARTS


def _gives_a_row(file: TypedFile, given: ast.Call) -> bool:
    return any(made.fullname in {"builtins.list", "typing.Sequence"} for made in file.classes_of(given))


def _is_text(key: ast.expr | None) -> bool:
    return isinstance(key, ast.Constant) and isinstance(key.value, str)


def _is_any_text(key: Type) -> bool:
    return any(isinstance(one, Instance) and one.type.fullname == "builtins.str" for one in values_in(key))


def _is_by_name(file: TypedFile, held: ast.expr) -> bool:
    found = file.type_of(held)
    kinds = [one for one in values_in(found) if isinstance(one, Instance) and one.args] if found is not None else []
    return any(
        _is_any_text(kind.args[0]) and any(base.fullname == _HOLDS_BY_NAME for base in kind.type.mro) for kind in kinds
    )


def _may_change(file: TypedFile) -> Iterator[Breach]:
    for line, made in file.classes.items():
        for field, held in _fields_held(made).items():
            if (changes := _changeable_in(held)) is not None:
                says = f"{made.name} is frozen but {changes}, which its {field} holds, is not. Hold a tuple, a frozenset or a Mapping"
                yield Breach("shapes", file.path, line, f"{made.fullname}.{field}", says)
    for (line, _), signature in file.signatures.items():
        for name, held in zip(signature.arg_names, signature.arg_types, strict=True):
            if (changes := _changeable_in(held)) is not None:
                says = (
                    f"This may change the {changes} that the caller handed in as {name}, and nothing says so. Take a Sequence, a "
                    "Mapping or an AbstractSet, and give back what is new"
                )
                yield Breach("shapes", file.path, line, f"{file.module}: {signature.name}({name})", says)


def _fields_held(made: TypeInfo) -> Mapping[str, Type]:
    return fields_of(made) if is_a_record(made) else {}


def _changeable_in(held: Type) -> str | None:
    return next((called(one) for one in everything_in(held, into_functions=False) if _may_be_changed(one)), None)


def _may_be_changed(held: Type) -> bool:
    is_sound = isinstance(held, Instance) and held.type.fullname == "array.array"
    return holds_changeable(held) and not is_sound
