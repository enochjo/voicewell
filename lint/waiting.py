import ast
from collections.abc import Iterator, Mapping
from pathlib import PurePath

from lint.rules import stands_in


def asks_over_and_over(python: Mapping[PurePath, str]) -> Iterator[str]:
    for path, body in python.items():
        for node in ast.walk(ast.parse(body)) if not stands_in(path) else ():
            match node:
                case ast.While(body=[ast.Expr(value=ast.Await(value=ast.Call(func=ast.Attribute(attr="sleep"))))]):
                    yield (
                        f"{path}:{node.lineno}: waiting: This asks {ast.unparse(node.test)} over and over. Wait for what "
                        "changes it, as first_done() of shared/tasks.py does"
                    )
                case _:
                    pass
