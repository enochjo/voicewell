import ast
from collections.abc import Mapping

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


def whole_name(file: TypedFile, node: ast.expr, imported: Mapping[str, tuple[str, int]]) -> str | None:
    if isinstance(file.holders.get(node), ast.Attribute):
        return None
    first, _, rest = ast.unparse(node).partition("(")[0].partition(".")
    return f"{imported[first][0]}.{rest}".rstrip(".") if first in imported else None
