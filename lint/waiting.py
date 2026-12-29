import ast
import re
from collections.abc import Iterator, Mapping
from pathlib import PurePath

from lint.one_place import its_own
from lint.rules import stands_in

CHANGES = frozenset(
    {
        *("add", "append", "appendleft", "clear", "difference_update", "discard", "extend", "extendleft", "insert"),
        *("heappop", "heappush", "intersection_update", "pop", "popitem", "popleft", "remove", "reverse"),
        *("setdefault", "sort", "symmetric_difference_update", "update"),
    }
)
_CONTAINERS = re.compile(
    r"\b(set|dict|list|deque|defaultdict|OrderedDict|Counter|Mutable\w+)\b[\[(.]|(?:=|\bor|\belse) [\[{]"
)
_HANDLES = re.compile(
    r"[:=] (?:None \| )?(?:(?:set|list)\[)?asyncio\.(?:Condition|Event|Future|Lock|Queue|Semaphore|Task|TaskGroup)\b"
)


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


def decides_and_waits(python: Mapping[PurePath, str]) -> Iterator[str]:
    for path, body in python.items():
        for keeper in ast.walk(ast.parse(body)) if _decides(path) else ():
            if isinstance(keeper, ast.ClassDef) and any(
                isinstance(node, ast.AsyncFunctionDef) for node in its_own(keeper)
            ):
                for fact, line in changing(keeper).items():
                    yield (
                        f"{path}:{line}: waiting: {keeper.name} waits, and changes {fact} meanwhile, when another may be "
                        f"halfway through using it. If {fact} says anything of what has a state, keep it in that state, and tell "
                        "the machine what happened. If not, do without it, or move all that reads and changes it to a class with "
                        "no async method, which gives back what to do"
                    )


def counts_and_waits(python: Mapping[PurePath, str]) -> Iterator[str]:
    for path, body in python.items():
        nodes = ast.walk(ast.parse(body)) if _decides(path) else ()
        for function in (node for node in nodes if isinstance(node, ast.AsyncFunctionDef)):
            for name, line in _kept_between_waits(function):
                yield (
                    f"{path}:{line}: waiting: {function.name} keeps in {name}, from one wait to the next, how far it has "
                    "got, and a restart forgets it. Keep it in the state of what this looks after"
                )


def _kept_between_waits(function: ast.AsyncFunctionDef) -> Iterator[tuple[str, int]]:
    for loop in (node for node in ast.walk(function) if isinstance(node, ast.While | ast.For | ast.AsyncFor)):
        steps = list(its_own(loop))
        if any(isinstance(step, ast.Await) for step in steps):
            yield from (kept for step in steps for kept in _kept_in_a_local(step))


def _kept_in_a_local(step: ast.AST) -> Iterator[tuple[str, int]]:
    match step:
        case ast.AugAssign(target=ast.Name(id=name), op=ast.Add() | ast.Sub() | ast.Mult()):
            yield name, step.lineno
        case ast.Assign(targets=[ast.Name(id=name)], value=ast.Constant(value=int() | str())):
            yield name, step.lineno
        case _:
            pass


def _decides(path: PurePath) -> bool:
    return not stands_in(path) and path.stem != "adapter"


def changing(keeper: ast.ClassDef) -> dict[str, int]:
    begun, changed = _begun(keeper), dict[str, int]()
    for method in keeper.body:
        if isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef) and method.name != "__init__":
            called = dict(_other_names(method))
            for target in (target for node in ast.walk(method) for target in _changed_by(node, begun, called=called)):
                fact = _fact(target, called)
                if fact is not None and _HANDLES.search(begun.get(fact, "")) is None:
                    changed.setdefault(fact, target.lineno)
    return changed


def _other_names(method: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[tuple[str, str]]:
    set_to: dict[str, list[ast.expr | None]] = {}
    for node in ast.walk(method):
        match node:
            case (
                ast.Assign(targets=[ast.Name(id=name)], value=value)
                | ast.NamedExpr(target=ast.Name(id=name), value=value)
            ):
                set_to.setdefault(name, []).append(value)
            case ast.AnnAssign(target=ast.Name(id=name), value=value):
                set_to.setdefault(name, []).append(value)
            case _:
                pass
    for name, values in set_to.items():
        match values:
            case [ast.Attribute(value=ast.Name(id="self"), attr=fact)]:
                yield name, fact
            case _:
                pass


def _begun(keeper: ast.ClassDef) -> dict[str, str]:
    begun: dict[str, str] = {}
    for part in keeper.body:
        match part:
            case ast.AnnAssign(target=ast.Name(id=fact)):
                begun[fact] = ast.unparse(part)
            case ast.FunctionDef() | ast.AsyncFunctionDef():
                for fact, given in _given(part):
                    begun.setdefault(fact, given)
            case _:
                pass
    return begun


def _given(method: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[tuple[str, str]]:
    handed_in = {each.arg: ast.unparse(each) for each in (*method.args.args, *method.args.kwonlyargs)}
    for node in ast.walk(method):
        if isinstance(node, ast.Assign | ast.AnnAssign):
            named = handed_in.get(node.value.id, "") if isinstance(node.value, ast.Name) else ""
            facts = [fact for target in _changed_by(node, {}, called={}) if (fact := _fact(target, {})) is not None]
            yield from ((fact, f"{ast.unparse(node)} {named}") for fact in facts)


def _changed_by(node: ast.AST, begun: Mapping[str, str], *, called: Mapping[str, str]) -> list[ast.expr]:
    match node:
        case ast.Assign(targets=targets) | ast.Delete(targets=targets):
            return [part for target in targets for part in _parts(target)]
        case ast.AnnAssign(target=target) | ast.For(target=target) | ast.AsyncFor(target=target):
            return _parts(target)
        case (
            ast.withitem(optional_vars=ast.expr() as target)
            | ast.AugAssign(target=ast.Attribute() | ast.Subscript() as target)
        ):
            return _parts(target)
        case _:
            changed = _changed_inside(node)
            return [changed] if changed is not None and _holds_several(changed, begun, called=called) else []


def _changed_inside(node: ast.AST) -> ast.expr | None:
    match node:
        case ast.Call(func=ast.Attribute(value=ast.Name(id="heapq"), attr=name), args=[changed, *_]) if name in CHANGES:
            return changed
        case ast.Call(func=ast.Attribute(value=changed, attr=name)) if name in CHANGES:
            return changed
        case ast.AugAssign(target=changed):
            return changed
        case _:
            return None


def _holds_several(changed: ast.expr, begun: Mapping[str, str], *, called: Mapping[str, str]) -> bool:
    return _CONTAINERS.search(begun.get(_fact(changed, called) or "", "")) is not None


def _parts(target: ast.expr) -> list[ast.expr]:
    match target:
        case ast.Tuple(elts=parts) | ast.List(elts=parts):
            return [inner for part in parts for inner in _parts(part)]
        case ast.Starred(value=part):
            return _parts(part)
        case ast.Name():
            return []
        case _:
            return [target]


def _fact(target: ast.expr, called: Mapping[str, str]) -> str | None:
    match target:
        case ast.Attribute(value=ast.Name(id="self"), attr=fact):
            return fact
        case ast.Name(id=name) | ast.NamedExpr(target=ast.Name(id=name)):
            return called.get(name)
        case ast.Subscript(value=kept) | ast.Attribute(value=kept):
            return _fact(kept, called)
        case _:
            return None
