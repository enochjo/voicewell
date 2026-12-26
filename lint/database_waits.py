import ast
from collections.abc import Iterator, Mapping
from pathlib import PurePath


def waits(python: Mapping[PurePath, str]) -> Iterator[str]:
    for path, body in python.items():
        breaches = {}
        for block in filter(_changes_the_database, ast.walk(ast.parse(body))):
            for inner in _run_inside(block):
                match inner:
                    case ast.Await() | ast.AsyncFor() | ast.AsyncWith() | ast.comprehension(is_async=1):
                        line = inner.target.lineno if isinstance(inner, ast.comprehension) else inner.lineno
                        breaches[line] = (
                            "This waits inside a `changing` block, so what others change meanwhile is undone if the "
                            "block fails, even a payment. Wait before the block or after it"
                        )
                    case ast.Yield() | ast.YieldFrom():
                        breaches[inner.lineno] = (
                            "This hands an open `changing` block to its caller, who could wait inside it. "
                            "Hand over what the block read, once it has closed"
                        )
                    case _:
                        pass
        yield from (f"{path}:{line}: database: {says}" for line, says in sorted(breaches.items()))


def _changes_the_database(block: ast.AST) -> bool:
    return isinstance(block, ast.With) and any(
        isinstance(item.context_expr, ast.Call)
        and isinstance(item.context_expr.func, ast.Attribute)
        and item.context_expr.func.attr == "changing"
        for item in block.items
    )


def _run_inside(block: ast.AST) -> Iterator[ast.AST]:
    for inner in ast.iter_child_nodes(block):
        if not isinstance(inner, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            yield inner
            yield from _run_inside(inner)
