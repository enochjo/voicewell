import ast
import importlib
import sys
from collections.abc import Callable, Iterator, Mapping
from collections.abc import Set as AbstractSet
from concurrent.futures import Future, ThreadPoolExecutor
from itertools import combinations
from pathlib import PurePath

from lint.files import TOP, listed
from lint.rules import is_test
from lint.typed import module_of

_TEXTS = (
    "Café, please.",
    "don't",
    "it's nine",
    "Hello World",
    "안녕하세요.",
    "คา",
    "កា",
    "កិ",
    "ស្ដី",
    "A  b",
    "",
    "twelve 12",
    "x-y",
    "É",
    "ok!",
    "I’m",
    "naïve café",
    "9:30",
    "…",
)
_NEEDS_ITS_SYSTEM = "adapter.py"
_ALIKE = 0.5
_FEWEST_ANSWERS = 5
_EVERY_TEXT = (
    *_TEXTS,
    *(f"{one} {_TEXTS[(at + apart) % len(_TEXTS)]}" for apart in (1, 3, 5, 7) for at, one in enumerate(_TEXTS)),
)
_TOUCHES_THE_MACHINE = ("os.", "shutil.", "subprocess.", "socket.", "tempfile.", "sqlite3.", "urllib.")

type _OfText = Callable[[str], object]


class _TouchesTheMachine(Exception):
    pass


def alike(functions: Mapping[str, _OfText], *, asks: Mapping[str, AbstractSet[str]]) -> Iterator[str]:
    with ThreadPoolExecutor(1) as pool:
        answers = {
            place: [_answered(pool.submit(function, text)) for text in _EVERY_TEXT]
            for place, function in functions.items()
        }
    answers = {place: given for place, given in answers.items() if len(set(given)) >= _FEWEST_ANSWERS}
    for one, other in combinations(answers, 2):
        (at, one_name), (there, other_name) = (place.split(" ") for place in (one, other))
        if other_name in asks[one] or one_name in asks[other]:
            continue
        told = zip(map(_squeezed, _EVERY_TEXT), answers[one], answers[other], strict=True)
        changed = [(mine, theirs) for text, mine, theirs in told if {mine, theirs} != {text}]
        same = sum(mine == theirs for mine, theirs in changed)
        if same >= max(_FEWEST_ANSWERS, _ALIKE * len(changed)):
            yield (
                f"{there} answers: {other_name} changes {same} of {len(changed)} texts just as {one_name} does, at "
                f"{at.rstrip(':')}. Have one ask the other, keep one, or have both ask what they share"
            )


def _answered(asked: Future[object]) -> str:
    failed = asked.exception()
    return _squeezed(asked.result()) if failed is None else repr(type(failed))


def _squeezed(answer: object) -> str:
    if isinstance(answer, list | tuple):
        return "".join(map(_squeezed, answer))
    return answer.replace(" ", "").replace("'", "") if isinstance(answer, str) else repr(answer)


def _of_text(tree: ast.Module) -> Iterator[ast.FunctionDef]:
    for node in tree.body:
        match node:
            case ast.FunctionDef(
                args=ast.arguments(args=[ast.arg(annotation=ast.Name(id="str"))], kwonlyargs=[]), returns=ast.expr()
            ):
                yield node
            case _:
                pass


def _refuse_the_machine(event: str, _given: tuple[object, ...]) -> None:
    if event.startswith(_TOUCHES_THE_MACHINE) or event == "open":
        raise _TouchesTheMachine(event)


def _breaches() -> list[str]:
    functions: dict[str, _OfText] = {}
    asks: dict[str, set[str]] = {}
    for path in _ours():
        tree = ast.parse((TOP / path).read_text())
        named = {
            node.name: {each.id for each in ast.walk(node) if isinstance(each, ast.Name)}
            for node in tree.body
            if isinstance(node, ast.FunctionDef)
        }
        for function in _of_text(tree):
            place = f"{path}:{function.lineno}: {function.name}"
            try:
                functions[place] = vars(importlib.import_module(module_of(path)))[function.name]
            except ImportError as failed:
                says = "If two modules import one another, move what both need to a third"
                return [f"{path}:1: answers: Python can't load this, so nothing it does was tried: {failed}. {says}"]
            asks[place] = _asked_by(function.name, named)
    sys.addaudithook(_refuse_the_machine)
    return list(alike(functions, asks=asks))


def _asked_by(function: str, named: Mapping[str, AbstractSet[str]]) -> set[str]:
    asked, looked_at = set[str](), [function]
    while looked_at:
        for name in named.get(looked_at.pop(), set()) - asked:
            asked.add(name)
            looked_at.append(name)
    return asked


def _ours() -> list[PurePath]:
    here = [path for path in listed() if path.is_relative_to("src/voicewell") and path.suffix == ".py"]
    return [path for path in here if not is_test(path) and path.name != _NEEDS_ITS_SYSTEM]


if __name__ == "__main__":
    breaches = _breaches()
    print(*breaches, sep="\n")
    sys.exit(1 if breaches else 0)
