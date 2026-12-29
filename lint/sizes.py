import ast
from collections.abc import Iterator, Mapping
from pathlib import PurePath

from lint.rules import is_test

_MOST_BRANCHES = 8
_MOST_RETURNS = 5
_MOST_METHODS = 14
_BRANCHES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.ExceptHandler,
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.Match,
)


def too_large(python: Mapping[PurePath, str]) -> Iterator[str]:
    for path, body in python.items():
        for node in ast.walk(ast.parse(body)):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                yield from _too_many_ways(path, node)
            if isinstance(node, ast.ClassDef) and not is_test(path):
                yield from _too_many_methods(path, node)


def _too_many_ways(path: PurePath, function: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[str]:
    inside = [node for node in ast.walk(function) if node is not function]
    branches = 1 + sum(isinstance(node, _BRANCHES) for node in inside)
    in_cases = [step for node in inside if isinstance(node, ast.match_case) for step in node.body]
    returns = sum(isinstance(node, ast.Return) and node not in in_cases for node in inside)
    for does, count, most in (("branches", branches, _MOST_BRANCHES), ("returns", returns, _MOST_RETURNS)):
        if count > most:
            yield (
                f"{path}:{function.lineno}: sizes: {function.name} {does} {count} times, over {most}. If it tells kinds or "
                "states apart, write one match that names each, which counts once. If not, name what one branch works out, "
                "and give it a function"
            )


def _too_many_methods(path: PurePath, made: ast.ClassDef) -> Iterator[str]:
    offered = [
        node.name
        for node in made.body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and not node.name.startswith("_")
    ]
    if len(offered) > _MOST_METHODS:
        yield (
            f"{path}:{made.lineno}: sizes: {made.name} offers {len(offered)} methods, over {_MOST_METHODS}. If the new one says "
            "something of a thing that has a state, tell its machine what happened through the method that does so already. "
            "If not, split the class by what each part knows"
        )
