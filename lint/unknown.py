import ast
from collections.abc import Iterator, Sequence

from mypy.types import AnyType, Instance, TupleType, Type

from lint.breach import Breach
from lint.rules import is_test, stands_in
from lint.typed import TypedFile, everything_in, is_of_a_library, values_in

_READERS = ("voicewell.shared.wire.",)
_UNREAD = "voicewell.shared.wire.Unread"
_READS_TYPES = frozenset({"scripts/checks/saved_records.py", "scripts/checks/phone_page_types.py"})
_TYPES_MADE = frozenset({"NewType"})
_BASES_FIRST_STEP = "super().__init__"
_ROWS = "sqlite3.Cursor"
_ARRAYS = ("numpy", "torch")
_GIVES_LAST = frozenset({"AsyncGenerator", "AsyncIterator", "Awaitable", "Coroutine", "Generator", "Iterator"})
_ONLY_LOOSELY_TYPED = (
    "ast.",
    "asyncio.",
    "builtins.",
    "collections.",
    "dataclasses.",
    "itertools.",
    "os.path.",
    "posixpath.",
    "random.",
    "re.",
    "voicewell.shared.tasks.",
)
_SAYS = (
    "Nothing says what {what} holds, so what is wrong in it is met far from here. Read it whole into a frozen record, "
    "with read_answer, read_by_name, read_rows or read_command"
)


def used_unread(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        if is_test(file.path) or f"{file.module}.".startswith(_READERS) or str(file.path) in _READS_TYPES:
            continue
        for node in file.nodes:
            if isinstance(node, ast.expr) and (_begins_unknown(file, node) or _searched_as_text(file, node)):
                what = ast.unparse(node)
                yield Breach("unknown", file.path, node.lineno, f"{file.module}: {what}", _SAYS.format(what=what))


def _searched_as_text(file: TypedFile, node: ast.expr) -> bool:
    match node:
        case ast.Call(func=ast.Attribute(value=held, attr="decode"), args=[], keywords=[]):
            return any(made.fullname == "builtins.bytes" for made in file.classes_of(held)) and not stands_in(file.path)
        case ast.Call(func=ast.Name(id="str" | "repr"), args=[held]) | ast.FormattedValue(value=held):
            return any(made.fullname == _UNREAD for made in file.classes_of(held))
        case _:
            return False


def _begins_unknown(file: TypedFile, node: ast.expr) -> bool:
    if ast.unparse(node) == _BASES_FIRST_STEP or not _is_unknown(file, node) or _goes_to_the_reader(file, node):
        return False
    if isinstance(node, ast.Name):
        return isinstance(node.ctx, ast.Store) and _comes_from_rows(file, node)
    parts = [part for part in ast.iter_child_nodes(node) if isinstance(part, ast.expr)]
    return not any(_is_unknown(file, part) for part in parts) and not any(_is_of_arrays(file, part) for part in parts)


def _comes_from_rows(file: TypedFile, name: ast.Name) -> bool:
    loops = (each for each in file.around(name) if isinstance(each, ast.For | ast.comprehension))
    return any(made.fullname == _ROWS for loop in loops for made in file.classes_of(loop.iter))


def _is_unknown(file: TypedFile, node: ast.expr) -> bool:
    held = file.type_of(node)
    if held is None or (isinstance(node, ast.Call) and _is_ours_to_trust(file, node.func)):
        return False
    return _is_anything(held) or (isinstance(node, ast.Call) and _holds_anything(held))


def _is_ours_to_trust(file: TypedFile, function: ast.expr) -> bool:
    if file.classes_said(function) or ast.unparse(function) in _TYPES_MADE:
        return True
    return any(name.startswith(_ONLY_LOOSELY_TYPED) for name in (file.asked(function), file.full_name(function)))


def _is_anything(held: Type) -> bool:
    return isinstance(held, AnyType) and not is_of_a_library(held)


def _holds_anything(held: Type) -> bool:
    for one in values_in(held):
        parts: Sequence[Type] = ()
        if isinstance(one, Instance) and not one.type.fullname.startswith(_ARRAYS):
            parts = one.args[-1:] if one.type.name in _GIVES_LAST else one.args
        elif isinstance(one, TupleType):
            parts = one.items
        if any(_is_anything(part) or _holds_anything(part) for each in parts for part in values_in(each)):
            return True
    return False


def _goes_to_the_reader(file: TypedFile, node: ast.expr) -> bool:
    holder = file.holders.get(node)
    return isinstance(holder, ast.Call) and node in holder.args and file.asked(holder.func).startswith(_READERS)


def _is_of_arrays(file: TypedFile, part: ast.expr) -> bool:
    held = file.type_of(part)
    if held is not None and any(isinstance(one, AnyType) for one in everything_in(held, into_functions=False)):
        return True
    return file.full_name(part).startswith(_ARRAYS) or any(
        base.fallback_to_any or base.fullname.startswith(_ARRAYS) for made in file.classes_of(part) for base in made.mro
    )
