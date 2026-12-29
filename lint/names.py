import ast
import re
from collections.abc import Collection, Iterator, Sequence
from pathlib import PurePath

from lint.breach import Breach
from lint.files import TOP
from lint.rules import is_test
from lint.typed import TypedFile
from lint.unions import is_a_record

_LISTED = [line.split() for line in (TOP / "lint/names.txt").read_text().splitlines()]
_ANYWHERE = frozenset(word for word, where in _LISTED if where == "any")
_IN_WHAT_DOES = _ANYWHERE | {word for word, where in _LISTED if where == "does"}
_ALONE = _ANYWHERE | {word for word, where in _LISTED if where == "alone"}
_PART = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+")
_FOLDERS_OF_OTHERS = frozenset({"adapter"})


def empty_names(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        for node in file.nodes:
            for name, words in _names_given(file, node):
                if (found := _empty_in(name, words)) is not None:
                    says = f"{found} of {name} says nothing of what this is or does. Name it for its job, or for what it holds"
                    yield Breach("names", file.path, getattr(node, "lineno", 1), f"{file.module}: {name}", says)


def empty_words_in(path: PurePath) -> Iterator[str]:
    for part in dict.fromkeys((*path.parent.parts, path.name.partition(".")[0])):
        if found := sorted(_IN_WHAT_DOES.intersection(_words_of(part))):
            yield f"{path}:1: folders: {found[0]} of {part} says nothing of what this does. Name it for its job"


def _words_of(name: str) -> list[str]:
    return [word.lower() for word in _PART.findall(name)]


def _empty_in(name: str, words: Collection[str]) -> str | None:
    parts = _words_of(name)
    listed = _ALONE.union(words) if len(parts) == 1 else words
    return next((part for part in parts if part in listed), None)


def _names_given(file: TypedFile, node: ast.AST) -> Iterator[tuple[str, Collection[str]]]:
    match node:
        case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) if not _is_named_by_others(node):
            yield name, _IN_WHAT_DOES
        case ast.ClassDef(name=name):
            yield name, _IN_WHAT_DOES
        case ast.arg(arg=name) if not _is_an_input_of_others(file, node):
            yield name, _ANYWHERE
        case ast.Name(id=name, ctx=ast.Store()) if not _is_a_suppliers_word(file, node):
            yield name, _ANYWHERE
        case ast.Attribute(attr=name, ctx=ast.Store()):
            yield name, _ANYWHERE
        case _:
            pass


def _is_named_by_others(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(ast.unparse(marked).rpartition(".")[2] == "override" for marked in function.decorator_list)


def _is_an_input_of_others(file: TypedFile, given: ast.arg) -> bool:
    function = next(
        (each for each in file.around(given) if isinstance(each, ast.FunctionDef | ast.AsyncFunctionDef)), None
    )
    takes_any = function is not None and given in {function.args.vararg, function.args.kwarg}
    return takes_any or (given.arg.startswith("tmp_path") and is_test(file.path))


def _is_a_suppliers_word(file: TypedFile, name: ast.Name) -> bool:
    holder = file.holders.get(name)
    record = file.holders.get(holder) if isinstance(holder, ast.AnnAssign) else None
    if not isinstance(record, ast.ClassDef) or file.path.stem not in _FOLDERS_OF_OTHERS:
        return False
    return is_a_record(file.classes[record.lineno]) and record.name.startswith("_")
