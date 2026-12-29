import ast
from collections.abc import Iterator, Sequence

from lint.breach import Breach
from lint.origins import Origins
from lint.rules import stands_in
from lint.typed import TypedFile, holds_changeable

_TAKES_OUT = frozenset({"pop", "popitem", "popleft"})


def state_open_to_others(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in (each for each in files if each.path.parts[0] == "src"):
        origins = Origins(file)
        for node in file.nodes:
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id == "self":
                says = "This calls something else self, so what it changes is hidden. Name it for what it is"
                yield Breach("owned", file.path, node.lineno, f"{file.module}: {ast.unparse(node)}", says)
            if (
                isinstance(node, ast.Return | ast.Yield)
                and not stands_in(file.path)
                and _gives_its_own(file, node, origins)
            ):
                says = (
                    "Whoever gets this holds what is kept, and sees it change. Give a copy, as tuple() or dict() makes"
                )
                yield Breach("owned", file.path, node.lineno, f"{file.module}: {ast.unparse(node)}", says)
        yield from () if stands_in(file.path) else _open_to_all(file)


def _open_to_all(file: TypedFile) -> Iterator[Breach]:
    for line, made in file.classes.items():
        for name, kept in made.names.items():
            if not name.startswith("_") and kept.type is not None and holds_changeable(kept.type):
                says = (
                    f"Whoever holds a {made.name} could change its {name}. Hold what can't change, as a tuple or a frozenset, or "
                    "offer a method that says what happened"
                )
                yield Breach("owned", file.path, line, f"{made.fullname}.{name}", says)


def _gives_its_own(file: TypedFile, given: ast.Return | ast.Yield, origins: Origins) -> bool:
    match given.value:
        case None:
            return False
        case ast.Call(func=ast.Attribute(attr=name)) if name in _TAKES_OUT:
            return False
        case value:
            held = file.type_of(value)
            is_its_own = any(origins.is_itself(owner) for owner, _ in origins.comes_from(value, frozenset()))
            return held is not None and holds_changeable(held) and is_its_own
