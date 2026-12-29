import ast
import re
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from pathlib import PurePath

_BESIDE = frozenset({"adapter.py", "fake.py"})
_ACCEPTED: Mapping[tuple[str, str], str] = {
    ("src/voicewell/faked_voicewell/served.py", "_SkippingClock"): (
        "the faked Voicewell runs in real time, and a whole conversation must be said in a moment. The real clock can't "
        "jump and the stepped one can't run by itself, so this holds the clock it is handed and adds only the jump"
    ),
}


def stood_in_for_twice(python: Mapping[PurePath, str]) -> Iterator[str]:
    trees = {path: ast.parse(body) for path, body in python.items()}
    ports = _ports(trees)
    beside = {
        made.name
        for path, tree in trees.items()
        if path.name in _BESIDE
        for made in _classes(tree)
        if any(asked <= _offered(made) for _, asked in ports.values())
    }
    fakes = {made.name for path, tree in trees.items() if path.name == "fake.py" for made in _classes(tree)}
    for path, tree in trees.items():
        if path.name == "fake.py" and path.parent / "adapter.py" not in trees:
            yield f"{path}:1: ports: Nothing outside is reached here, so there is nothing to fake. Play the real thing"
        yield from _one_more_stand_in(path, _classes(tree), ports)
        yield from _keeps_count_of_its_calls(path, tree) if path.name == "fake.py" else ()
        for made in _classes(tree) if path.name != "fake.py" else ():
            if based_on := sorted(_bases(made) & fakes):
                yield (
                    f"{path}:{made.lineno}: ports: {made.name} changes what {based_on[0]} does, away from it. Give {based_on[0]} "
                    "what this needs"
                )
        for node in (each for each in ast.walk(tree) if isinstance(each, ast.expr | ast.pattern)):
            if (asked_of := _asks_which(node)) & beside:
                yield (
                    f"{path}:{node.lineno}: ports: This asks whether it was given {' or '.join(sorted(asked_of & beside))}. "
                    "Ask the port for what it needs, whichever it was given"
                )


def _keeps_count_of_its_calls(path: PurePath, tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        match node:
            case (
                ast.AugAssign(target=ast.Attribute(value=ast.Name(id="self"), attr=kept), value=ast.Constant(value=1))
                | ast.Call(
                    func=ast.Attribute(value=ast.Attribute(value=ast.Name(id="self"), attr=kept), attr="append"),
                    args=[ast.Constant()],
                )
            ) if not kept.startswith("_"):
                yield (
                    f"{path}:{node.lineno}: ports: {kept} says which calls were made, which nobody outside can see. Keep "
                    "what came of them, as the real thing would"
                )
            case _:
                pass


def _one_more_stand_in(
    path: PurePath, classes: Sequence[ast.ClassDef], ports: Mapping[str, tuple[PurePath, set[str]]]
) -> Iterator[str]:
    for port, (home, asked) in ports.items():
        standing = [made for made in classes if not _is_a_port(made) and _stands_for(made, port, asked)]
        is_beside = path.parent == home and path.name in _BESIDE
        for made in standing[1 if is_beside else 0 :]:
            if (str(path), made.name) not in _ACCEPTED:
                yield (
                    f"{path}:{made.lineno}: ports: {made.name} is one more stand-in for {port}, whose adapter and one "
                    f"fake are in {home}. Give one of those what this needs"
                )


def _stands_for(made: ast.ClassDef, port: str, asked: AbstractSet[str]) -> bool:
    return asked <= _offered(made) or port in _bases(made)


def _ports(trees: Mapping[PurePath, ast.Module]) -> dict[str, tuple[PurePath, set[str]]]:
    found = {}
    for path, tree in trees.items():
        reaches = trees.get(path.parent / "adapter.py")
        reaching = [] if reaches is None else _classes(reaches)
        for port in _classes(tree):
            asked = _offered(port)
            if _is_a_port(port) and asked and any(asked <= _offered(each) for each in reaching):
                found[port.name] = (path.parent, asked)
    return found


def _asks_which(node: ast.expr | ast.pattern) -> set[str]:
    match node:
        case ast.Call(func=ast.Name(id="isinstance" | "issubclass"), args=[_, which]):
            return set(re.findall(r"\w+", ast.unparse(which)))
        case ast.MatchClass(cls=which):
            return {ast.unparse(which).rpartition(".")[2]}
        case ast.Compare(left=ast.Call(func=ast.Name(id="type")), comparators=[which]):
            return set(re.findall(r"\w+", ast.unparse(which)))
        case _:
            return set()


def _classes(tree: ast.Module) -> list[ast.ClassDef]:
    return [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]


def _bases(made: ast.ClassDef) -> set[str]:
    return {ast.unparse(base).partition("[")[0].rpartition(".")[2] for base in made.bases}


def _is_a_port(made: ast.ClassDef) -> bool:
    return "Protocol" in _bases(made)


def _offered(made: ast.ClassDef) -> set[str]:
    functions = (each for each in made.body if isinstance(each, ast.FunctionDef | ast.AsyncFunctionDef))
    return {each.name for each in functions if not each.name.startswith("_")}
