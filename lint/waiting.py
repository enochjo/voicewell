import ast
from collections.abc import Iterator, Mapping
from pathlib import PurePath

from lint.rules import stands_in


def asks_over_and_over(python: Mapping[PurePath, str]) -> Iterator[str]:
    for path, body in python.items():
        for node in ast.walk(ast.parse(body)) if not stands_in(path) else ():
            if isinstance(node, ast.While | ast.For | ast.AsyncFor) and (
                _only_looks_and_sleeps(node) or _sleeps_until_it_is_so(node)
            ):
                yield (
                    f"{path}:{node.lineno}: waiting: This looks again and again at what our own code changes. Wait for what "
                    "changes it, as first_done() of shared/tasks.py does"
                )


def _waits_in(loop: ast.While | ast.For | ast.AsyncFor) -> list[ast.expr]:
    return [node.value for step in loop.body for node in ast.walk(step) if isinstance(node, ast.Await)]


def _is_a_sleep(waited: ast.expr) -> bool:
    return isinstance(waited, ast.Call) and ast.unparse(waited.func).endswith("sleep")


def _only_looks_and_sleeps(loop: ast.While | ast.For | ast.AsyncFor) -> bool:
    waits = _waits_in(loop)
    goes_on = [step for step in loop.body if not isinstance(step, ast.If)]
    is_only_a_look = all(
        isinstance(step, ast.Expr) and isinstance(step.value, ast.Await) and _is_a_sleep(step.value.value)
        for step in goes_on
    )
    return bool(waits) and all(map(_is_a_sleep, waits)) and is_only_a_look


def _sleeps_until_it_is_so(loop: ast.While | ast.For | ast.AsyncFor) -> bool:
    asks_itself = isinstance(loop, ast.While) and any(
        isinstance(node, ast.Call) and ast.unparse(node.func).startswith("self.") for node in ast.walk(loop.test)
    )
    return asks_itself and any(map(_is_a_sleep, _waits_in(loop)))
