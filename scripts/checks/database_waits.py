"""The database's check: fails, naming each place, when code waits inside a `changing` block of the Front desk's database,
or hands an open one to a caller, who could wait inside it."""

import ast
import sys
from collections.abc import Iterator

from checkout import ROOT, kept_files


def changes_the_database(block: ast.AST) -> bool:
    return isinstance(block, ast.With) and any(
        isinstance(item.context_expr, ast.Call)
        and isinstance(item.context_expr.func, ast.Attribute)
        and item.context_expr.func.attr == "changing"
        for item in block.items
    )


def run_inside(block: ast.AST) -> Iterator[ast.AST]:
    """Everything run inside `block`, so not what a function only defined there does once called."""
    for inner in ast.iter_child_nodes(block):
        if not isinstance(inner, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            yield inner
            yield from run_inside(inner)


def waits_in(path: str) -> list[str]:
    breaches = {}
    for block in ast.walk(ast.parse((ROOT / path).read_text(), filename=path)):
        if not changes_the_database(block):
            continue
        for inner in run_inside(block):
            match inner:
                case ast.Await() | ast.AsyncFor() | ast.AsyncWith() | ast.comprehension(is_async=1):
                    line = inner.target.lineno if isinstance(inner, ast.comprehension) else inner.lineno
                    breaches[line] = "waits inside a `changing` block"
                case ast.Yield() | ast.YieldFrom():
                    breaches[inner.lineno] = "hands an open `changing` block to its caller, who could wait inside it"
                case _:
                    pass
    return [f"{path}:{line}: this {does}" for line, does in sorted(breaches.items())]


if __name__ == "__main__":
    breaches = [
        breach for path in kept_files() if path.startswith("src/") and path.endswith(".py") for breach in waits_in(path)
    ]
    print("\n".join(breaches))
    sys.exit(1 if breaches else 0)
