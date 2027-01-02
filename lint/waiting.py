import ast
import re
from collections.abc import Iterator, Mapping
from pathlib import PurePath

from lint.one_place import its_own
from lint.rules import stands_in

_CHANGES = frozenset(
    {
        *("add", "append", "appendleft", "clear", "difference_update", "discard", "extend", "extendleft", "insert"),
        *("heappop", "heappush", "intersection_update", "pop", "popitem", "popleft", "remove", "reverse"),
        *("setdefault", "sort", "update"),
    }
)
_CONTAINERS = re.compile(
    r"\b(set|dict|list|deque|defaultdict|OrderedDict|Counter|Mutable\w+|Weak\w+)\b[\[(.]|(?:=|\bor|\belse) [\[{]"
)
_HANDLES = re.compile(
    r"[:=] (?:None \| )?(?:(?:set|list)\[)?asyncio\.(?:Condition|Event|Future|Lock|Queue|Semaphore|Task|TaskGroup)\b"
)

_REACHES_OUT = "adapter"
_KEPT_BY = re.compile(r"\[(\w+)")
_KIND = re.compile(r"= (\w+)\(|\w: '?(\w+)")


def decides_and_waits(python: Mapping[PurePath, str]) -> Iterator[str]:
    trees = {path: ast.parse(body) for path, body in python.items() if decides(path)}
    id_types = {id_type for tree in trees.values() for id_type in _id_types(tree)}
    for path, tree in trees.items():
        keepers = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef) and ever_waits(node)]
        for keeper, fact, line in ((each, *changed) for each in keepers for changed in _changing(each).items()):
            kept_by = _KEPT_BY.findall(begun_as(keeper).get(fact, ""))
            if path.stem != _REACHES_OUT or not id_types.isdisjoint(kept_by):
                yield (
                    f"{path}:{line}: waiting: {keeper.name} waits, and changes {fact} meanwhile. Keep {fact} in a class "
                    "that never waits, which is told what happened and hands back what to ask"
                )


def decides(path: PurePath) -> bool:
    return not stands_in(path) and path.stem != "faked"


def _id_types(tree: ast.Module) -> Iterator[str]:
    for node in tree.body:
        match node:
            case ast.Assign(value=ast.Call(func=ast.Name(id="NewType"), args=[ast.Constant(value=str(name)), _])):
                yield name
            case _:
                pass


def ever_waits(keeper: ast.ClassDef) -> bool:
    return any(isinstance(node, ast.AsyncFunctionDef) for node in its_own(keeper))


def _changing(keeper: ast.ClassDef) -> dict[str, int]:
    changed: dict[str, int] = {}
    for facts in changes_by_method(keeper).values():
        changed |= {fact: line for fact, line in facts.items() if fact not in changed}
    return changed


def changes_by_method(keeper: ast.ClassDef) -> dict[str, dict[str, int]]:
    begun, changes = begun_as(keeper), dict[str, dict[str, int]]()
    for method in keeper.body:
        if isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef) and method.name != "__init__":
            called, changed = dict(other_names(method)), changes.setdefault(method.name, {})
            changed |= changes_in(method, begun, called=called)
    return changes


def changes_in(part: ast.AST, begun: Mapping[str, str], *, called: Mapping[str, str]) -> dict[str, int]:
    changed: dict[str, int] = {}
    for target in (target for node in ast.walk(part) for target in _changed_by(node, begun, called=called)):
        fact = _fact(target, called)
        if fact is not None and _HANDLES.search(begun.get(fact, "")) is None:
            changed.setdefault(fact, target.lineno)
    return changed


def other_names(method: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[tuple[str, str]]:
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


def kinds_held(keeper: ast.ClassDef) -> dict[str, str]:
    kinds = {fact: _KIND.search(begun) for fact, begun in begun_as(keeper).items()}
    return {fact: kind[1] or kind[2] for fact, kind in kinds.items() if kind is not None}


def begun_as(keeper: ast.ClassDef) -> dict[str, str]:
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
        case ast.Call(func=ast.Attribute(value=ast.Name(id="heapq"), attr=name), args=[changed, *_]) if (
            name in _CHANGES
        ):
            return changed
        case ast.Call(func=ast.Attribute(value=changed, attr=name)) if name in _CHANGES:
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
