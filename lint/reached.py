import ast
from collections.abc import Iterator, Mapping
from collections.abc import Set as AbstractSet

from lint.typed import TypedFile


def imported_into(file: TypedFile) -> dict[str, tuple[str, int]]:
    found: dict[str, tuple[str, int]] = {}
    for node in file.nodes:
        if isinstance(node, ast.Import):
            for one in node.names:
                first = one.name.partition(".")[0]
                found[one.asname or first] = (one.name if one.asname else first, node.lineno)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found |= {one.asname or one.name: (f"{node.module}.{one.name}", node.lineno) for one in node.names}
    return found


def reached_by(
    file: TypedFile, node: ast.AST, *, imported: Mapping[str, tuple[str, int]], banned: AbstractSet[str]
) -> Iterator[tuple[str, int]]:
    if isinstance(node, ast.Name | ast.Attribute):
        first, _, rest = ast.unparse(node).partition(".")
        whole = f"{imported[first][0]}.{rest}".rstrip(".") if first in imported else ""
        is_outermost = not isinstance(file.holders.get(node), ast.Attribute)
        if is_outermost and any(whole == one or whole.startswith(f"{one}.") for one in banned):
            yield whole, node.lineno
