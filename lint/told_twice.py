import ast
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from mypy.nodes import TypeInfo
from mypy.types import CallableType, Instance, Type

from lint.breach import Breach
from lint.rules import stands_in
from lint.typed import Function, TypedFile, everything_in, holds_changeable, is_a_constant, values_in
from lint.unions import fields_of, is_a_record

_KEEPS_ANSWERS = frozenset({"cache", "lru_cache", "functools.cache", "functools.lru_cache"})
_READS_A_TABLE = "voicewell.front_desk.database.Database.read"
_WRITES_DOLLARS = "voicewell.shared.money"
_A_SUM_FOLLOWS = re.compile(r"\$(?:$|\{|%)")
_FEWEST_LETTERS = 5
_FEWEST_LETTERS_OF_A_PART = 8
_FEWEST_FIELDS = 3


@dataclass(frozen=True)
class _Constant:
    name: str
    file: TypedFile
    line: int


def facts_told_twice(files: Sequence[TypedFile]) -> Iterator[Breach]:
    shipped = [file for file in files if not stands_in(file.path)]
    constants = {text: kept for file in shipped for text, kept in _texts_named(file)}
    records = {
        made.fullname: made
        for file in shipped
        for made in file.classes.values()
        if is_a_record(made) and not made.name.startswith("_")
    }
    for file in shipped:
        yield from _copied(file, records)
        for node in file.nodes:
            yield from _typed_again(file, node, constants)
            if (says := _kept_beside(file, node) or _answer_kept(file, node) or _dollars(file, node)) is not None:
                line = getattr(node, "lineno", 1)
                yield Breach("facts", file.path, line, f"{file.module}: {ast.unparse(node)[:60]}", says)


def _texts_named(file: TypedFile) -> Iterator[tuple[str, _Constant]]:
    for node in file.tree.body:
        match node:
            case (
                ast.Assign(targets=[ast.Name(id=name)], value=ast.Constant(value=str(text)))
                | ast.AnnAssign(target=ast.Name(id=name), value=ast.Constant(value=str(text)))
            ) if is_a_constant(name) and len(text) >= _FEWEST_LETTERS:
                yield text, _Constant(name, file, node.lineno)
            case _:
                pass


def _typed_again(file: TypedFile, node: ast.AST, constants: Mapping[str, _Constant]) -> Iterator[Breach]:
    if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
        return
    for kept in (each for text, each in constants.items() if text == node.value or _begins_with(node.value, text=text)):
        if (kept.file, kept.line) != (file, node.lineno):
            says = f"{kept.name} at {kept.file.path}:{kept.line} says {node.value!r} already. Use it, so that both change as one"
            yield Breach("facts", file.path, node.lineno, f"{file.module}: {node.value}", says)


def _begins_with(whole: str, *, text: str) -> bool:
    return len(text) >= _FEWEST_LETTERS_OF_A_PART and not text[-1].isalnum() and whole.startswith(text)


def _copied(file: TypedFile, records: Mapping[str, TypeInfo]) -> Iterator[Breach]:
    for line, made in file.classes.items():
        fields = {(name, str(held)) for name, held in fields_of(made).items()} if is_a_record(made) else set()
        for other in records.values() if len(fields) >= _FEWEST_FIELDS else ():
            theirs = {(name, str(held)) for name, held in fields_of(other).items()}
            if other.module_name != made.module_name and fields <= theirs:
                says = f"{other.fullname} holds all that {made.name} does. Use that one, so that a field is told once"
                yield Breach("facts", file.path, line, made.fullname, says)


def _kept_beside(file: TypedFile, node: ast.AST) -> str | None:
    match node:
        case ast.Assign(targets=[ast.Attribute(value=ast.Name(id="self"), attr=fact)], value=value):
            if any(isinstance(each, ast.Call) and file.asked(each.func) == _READS_A_TABLE for each in ast.walk(value)):
                return f"{fact} says again what a table holds, and is wrong once the table changes. Read it when it is asked for"
            if isinstance(value, ast.Attribute) and _is_worked_out_by_itself(file, value):
                return f"{fact} says again what {ast.unparse(value)} works out, and is wrong once that changes. Ask for that"
        case _:
            pass
    return None


def _is_worked_out_by_itself(file: TypedFile, value: ast.Attribute) -> bool:
    keeper = next((each for each in file.around(value) if isinstance(each, ast.ClassDef)), None)
    properties = {
        each.name
        for each in (() if keeper is None else keeper.body)
        if isinstance(each, ast.FunctionDef) and "property" in map(ast.unparse, each.decorator_list)
    }
    return ast.unparse(value.value) == "self" and value.attr in properties


def _answer_kept(file: TypedFile, node: ast.AST) -> str | None:
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) or not _keeps_its_answers(node):
        return None
    signature = file.signature(node)
    if signature is None or not any(map(_may_change, signature.arg_types)):
        return None
    return f"{node.name} keeps its first answer for good, though what it is given changes. Ask again each time"


def _keeps_its_answers(function: Function) -> bool:
    return any(ast.unparse(mark).partition("(")[0] in _KEEPS_ANSWERS for mark in function.decorator_list)


def _may_change(given: Type) -> bool:
    return holds_changeable(given) or any(
        isinstance(one, CallableType) or (isinstance(one, Instance) and _is_ours_and_changes(one.type))
        for one in everything_in(given, into_functions=False)
    )


def _is_ours_and_changes(made: TypeInfo) -> bool:
    return made.fullname.startswith("voicewell.") and not (is_a_record(made) or made.is_newtype or made.is_enum)


def _dollars(file: TypedFile, node: ast.AST) -> str | None:
    if file.module == _WRITES_DOLLARS or not isinstance(node, ast.Constant) or not isinstance(node.value, str):
        return None
    if _A_SUM_FOLLOWS.search(node.value) and not isinstance(file.holders.get(node), ast.Call):
        return f"Only {_WRITES_DOLLARS} writes a sum in dollars, so that every one looks the same. Ask it"
    return None


def changeable_at_the_top(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        held_by_a_class = [step for made in file.tree.body if isinstance(made, ast.ClassDef) for step in made.body]
        for name in (each for step in (*file.tree.body, *held_by_a_class) for each in _named_once(step)):
            held = file.type_of(name)
            if held is not None and (holds_changeable(held) or any(map(_is_a_keeper, values_in(held)))):
                says = (
                    f"Every caller shares {name.id}, whoever they are, for as long as the program runs. Keep it in a class "
                    "that is made where the program starts"
                )
                yield Breach("facts", file.path, name.lineno, f"{file.module}: {name.id}", says)


def _named_once(step: ast.stmt) -> Iterator[ast.Name]:
    match step:
        case ast.Assign(targets=[ast.Name() as name]) | ast.AnnAssign(target=ast.Name() as name, value=ast.expr()):
            if name.id != "__all__":
                yield name
        case _:
            pass


def _is_a_keeper(held: Type) -> bool:
    return isinstance(held, Instance) and (
        _is_ours_and_changes(held.type) or held.type.module_name.startswith("asyncio.")
    )
