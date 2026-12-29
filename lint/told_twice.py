import ast
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from mypy.nodes import TypeInfo

from lint.breach import Breach
from lint.rules import stands_in
from lint.typed import TypedFile, is_a_constant
from lint.unions import fields_of, is_a_record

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
            if (says := _dollars(file, node)) is not None:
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


def _dollars(file: TypedFile, node: ast.AST) -> str | None:
    if file.module == _WRITES_DOLLARS or not isinstance(node, ast.Constant) or not isinstance(node.value, str):
        return None
    if _A_SUM_FOLLOWS.search(node.value) and not isinstance(file.holders.get(node), ast.Call):
        return f"Only {_WRITES_DOLLARS} writes a sum in dollars, so that every one looks the same. Ask it"
    return None
