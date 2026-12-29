import ast
import re
from collections.abc import Iterator

from mypy.nodes import TypeInfo
from mypy.types import Instance, LiteralType, NoneType, TupleType, Type

from lint.breach import Breach
from lint.machines import kept_in
from lint.rules import stands_in
from lint.typed import TypedFile, is_yes_or_no, values_in
from lint.unions import Classes, fields_of, is_a_record, is_as_a_supplier_says_it
from lint.waiting import changing

_TWO = 2
_MANY = 3
_NAMES_ITS_KIND = re.compile(r"_?(?:kind|type|variant|sort|mode|status|state|stage|phase|step)")


def hidden_states(classes: Classes) -> Iterator[Breach]:
    in_a_union = classes.said_together
    for file in classes.files:
        for line, made in file.classes.items():
            if is_a_record(made):
                yield from _several_in_one(file, line, made)
            elif not stands_in(file.path):
                yield from _kept_as_words(classes, file, line, made=made)
            for base in made.mro[1:]:
                if base.fullname in in_a_union:
                    says = (
                        f"{base.name} is one of several, so whatever asks for {base.name} takes {made.name} too without a "
                        "word. Declare it apart, and name both"
                    )
                    yield Breach("states", file.path, line, made.fullname, says)


def _several_in_one(file: TypedFile, line: int, made: TypeInfo) -> Iterator[Breach]:
    held = fields_of(made)
    yes_or_no = [name for name, kind in held.items() for _ in range(_one_of_two(kind))]
    if len(yes_or_no) > 1:
        says = (
            f"{' and '.join(dict.fromkeys(yes_or_no))} of {made.name} are several states in disguise. Name each state, in one field or "
            "as a record each"
        )
        yield Breach("states", file.path, line, made.fullname, says)
    missing = [] if stands_in(file.path) else [name for name, kind in held.items() if _may_be_missing(kind)]
    if len(missing) >= _MANY:
        says = (
            f"{', '.join(missing)} of {made.name} may each be missing, and nothing says which go together. Make each state "
            "a record that holds only what it has"
        )
        yield Breach("states", file.path, line, made.fullname, says)
    words = {} if is_as_a_supplier_says_it(made) else held
    kinds = [name for name, kind in words.items() if _is_one_of_some_words(name, kind)]
    may_be_missing = [name for name, kind in held.items() if _may_be_missing(kind) and name not in kinds]
    if kinds and may_be_missing:
        says = (
            f"{kinds[0]} says which kind of {made.name} this is, and {' and '.join(may_be_missing)} may be missing for "
            "some. Make each kind a record that holds only what it has"
        )
        yield Breach("states", file.path, line, made.fullname, says)


def _one_of_two(kind: Type) -> int:
    inner = [each for value in values_in(kind) if isinstance(value, TupleType) for each in value.items]
    words = [value for value in values_in(kind) if isinstance(value, LiteralType)]
    return sum(map(_one_of_two, inner)) or int(is_yes_or_no(kind) or len(words) == _TWO)


def _kept_as_words(classes: Classes, file: TypedFile, line: int, *, made: TypeInfo) -> Iterator[Breach]:
    keeper = next((node for node in file.nodes if isinstance(node, ast.ClassDef) and node.lineno == line), None)
    if keeper is None:
        return
    held, changed = fields_of(made), changing(keeper)
    in_words = {fact for fact in changed if fact in held and _is_one_of_some_words(fact, held[fact])}
    in_words |= _set_to_text(keeper) & changed.keys()
    in_words |= {fact for fact in changed if fact in held and _holds_a_word(classes, held[fact])}
    several = [fact for fact in changed if fact in held and (is_yes_or_no(held[fact]) or _may_be_missing(held[fact]))]
    for fact in sorted(in_words):
        says = (
            f"{made.name} keeps in words how far it has got, in {fact}. Make each state a record, and move between them"
        )
        yield Breach("states", file.path, changed[fact], made.fullname, says)
    if len(several) > 1:
        says = (
            f"{made.name} changes {' and '.join(several)} one at a time, which are states in disguise. Name each state"
        )
        yield Breach("states", file.path, changed[several[1]], made.fullname, says)


def _holds_a_word(classes: Classes, held: Type) -> bool:
    kept = [classes.ours[name] for value in kept_in(held) for name in classes.one_of(value)]
    return any(
        _is_one_of_some_words(name, kind)
        for made in kept
        if is_a_record(made)
        for name, kind in fields_of(made).items()
    )


def _set_to_text(keeper: ast.ClassDef) -> set[str]:
    return {
        part.attr
        for node in ast.walk(keeper)
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
        and node.value.value
        for target in node.targets
        for part in ast.walk(target)
        if isinstance(part, ast.Attribute)
    }


def _is_one_of_some_words(name: str, kind: Type) -> bool:
    values = list(values_in(kind))
    words = [value for value in values if isinstance(value, LiteralType) and not isinstance(value.value, bool)]
    is_named_so = _NAMES_ITS_KIND.fullmatch(name) is not None
    return (
        len(words) > 1
        or any(isinstance(value, Instance) and value.type.is_enum for value in values)
        or (
            is_named_so
            and any(isinstance(v, Instance) and v.type.fullname in {"builtins.str", "builtins.int"} for v in values)
        )
    )


def _may_be_missing(kind: Type) -> bool:
    return any(isinstance(value, NoneType) for value in values_in(kind))
