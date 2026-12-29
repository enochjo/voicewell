import ast
import re
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from pathlib import PurePath

from lint.rules import is_test, stands_in
from lint.typed import Function, TypedFile, is_a_constant, module_of

_SENT_BY = frozenset({"written", "asdict", "as_environment"})
_TELLS_APART = frozenset({"set", "frozenset", "AbstractSet", "dict", "Mapping", "defaultdict", "Counter"})
_ASKS_WHAT_IT_IS = frozenset({"isinstance", "issubclass", "cast"})
_GOES_NO_FURTHER = frozenset({"", "return", "return None", "continue"})
_OURS = ("voicewell.", "builtins.", "typing.")
_PLAIN_KINDS = frozenset({"builtins.bytes", "builtins.float", "builtins.int", "builtins.str"})
_NAME = re.compile(r"\w+")
_READ_IN_SHELL = re.compile(r"\.(\w+)")


@dataclass(frozen=True)
class _Declared:
    path: PurePath
    function: Function
    owner: ast.ClassDef | None


@dataclass(frozen=True)
class _Call:
    path: PurePath
    call: ast.Call


@dataclass(frozen=True)
class _OneCall:
    call: ast.Call
    called: Mapping[str, str]


def shallows(every: Sequence[TypedFile], *, shell: str) -> Iterator[str]:
    files = [file for file in every if not _is_only_a_test(file.path)]
    declared = {name: each for file in files if _is_ours(file.path) for name, each in _functions(file)}
    ports = _ports(files)
    calls: defaultdict[str, list[_Call]] = defaultdict(list)
    handed_on = set[str]()
    for file in every:
        called = {id(node.func) for node in file.nodes if isinstance(node, ast.Call)}
        for node in file.nodes:
            if isinstance(node, ast.Call) and (name := file.named(node.func)) in declared:
                calls[name].append(_Call(file.path, node))
            elif isinstance(node, ast.Name | ast.Attribute) and id(node) not in called and (name := file.named(node)):
                handed_on.add(name)
    named_in_shell = frozenset(_READ_IN_SHELL.findall(shell))
    yield from _unread(files, named_in_shell.union(*ports.values()))
    modules = {module_of(file.path): file.path for file in files if _is_ours(file.path)}
    for file in files:
        yield from _only_passed_on(file, modules, calls=calls, ports=ports)
        yield from _made_for_one_ask(file)
    yield from _always_the_same({name: each for name, each in declared.items() if name not in handed_on}, calls)
    yield from _missing_met_alike(files, declared)


def _ports(files: Sequence[TypedFile]) -> dict[str, set[str]]:
    return {
        f"{module_of(file.path)}.{node.name}": {name for name, _ in _members(node)}
        for file in files
        for node in file.tree.body
        if isinstance(node, ast.ClassDef) and _is_a_port(node)
    }


def _is_ours(path: PurePath) -> bool:
    return path.is_relative_to("src")


def _is_only_a_test(path: PurePath) -> bool:
    return is_test(path) and path.name != "fake.py"


def _functions(file: TypedFile) -> Iterator[tuple[str, _Declared]]:
    module = module_of(file.path)
    for node in file.tree.body:
        match node:
            case ast.FunctionDef() | ast.AsyncFunctionDef():
                yield f"{module}.{node.name}", _Declared(file.path, node, None)
            case ast.ClassDef():
                for inner in node.body:
                    if isinstance(inner, ast.FunctionDef | ast.AsyncFunctionDef):
                        yield f"{module}.{node.name}.{inner.name}", _Declared(file.path, inner, node)
            case _:
                pass


def _is_a_port(owner: ast.ClassDef) -> bool:
    return any(ast.unparse(base).partition("[")[0] == "Protocol" for base in owner.bases)


def _unread(files: Sequence[TypedFile], used_by_name: AbstractSet[str]) -> Iterator[str]:
    read, sent = {each for file in files for node in file.nodes for each in _read_by(file, node)}, _sent(files)
    for file in files:
        made_here = [node for node in file.tree.body if isinstance(node, ast.ClassDef)]
        for made in (each for each in made_here if each.name not in sent and _is_all_ours(file, each)):
            known = set[str]() if _is_a_port(made) else used_by_name
            for name, line in _members(made):
                if (f"{module_of(file.path)}.{made.name}", name) not in read and name not in known:
                    yield f"{file.path}:{line}: unread: Nothing but a test reads {name} of {made.name}. Take it out"


def _is_all_ours(file: TypedFile, made: ast.ClassDef) -> bool:
    info = file.made[made.name]
    is_ours = all(base.fullname.startswith(_OURS) for base in info.mro)
    return is_ours and info.typeddict_type is None and not stands_in(file.path)


def _read_by(file: TypedFile, node: ast.AST) -> Iterator[tuple[str, str]]:
    match node:
        case ast.Attribute(value=owner, attr=name, ctx=ast.Load()):
            for made in file.classes_of(owner):
                yield from ((base.fullname, name) for base in made.mro if name in base.names)
        case ast.MatchClass(cls=owner, patterns=patterns, kwd_attrs=named):
            for made in file.classes_of(owner):
                fields = [name for name in made.names if "__" not in name]
                yield from ((made.fullname, name) for name in (*named, *fields[: len(patterns)]))
        case _:
            pass


def _members(owner: ast.ClassDef) -> Iterator[tuple[str, int]]:
    for node in owner.body:
        match node:
            case ast.AnnAssign(target=ast.Name(id=name)) if not name.startswith("__"):
                yield name, node.lineno
            case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) if not name.startswith("__"):
                if not any(ast.unparse(marked) == "override" for marked in node.decorator_list):
                    yield name, node.lineno
            case _:
                pass


def _sent(files: Sequence[TypedFile]) -> set[str]:
    types = {node.name: node for file in files for node in file.tree.body if isinstance(node, ast.ClassDef)}
    aliases = {node.name.id: node.value for file in files for node in file.tree.body if isinstance(node, ast.TypeAlias)}
    looked_at = [
        name for file in files for node in file.nodes for name in (*_handed_whole(file, node), *_told_apart(file, node))
    ]
    sent = set[str]()
    while looked_at:
        name = looked_at.pop()
        if name not in sent:
            sent.add(name)
            if name in aliases:
                looked_at.extend(_names(aliases[name]))
            if name in types:
                looked_at.extend(
                    word
                    for each in types[name].body
                    if isinstance(each, ast.AnnAssign)
                    for word in _names(each.annotation)
                )
    return sent


def _told_apart(file: TypedFile, node: ast.AST) -> Iterator[str]:
    match node:
        case ast.Subscript(value=ast.Name(id=holder), slice=held) if holder in _TELLS_APART:
            yield from _names(held.elts[0] if isinstance(held, ast.Tuple) else held)
        case ast.Compare(left=one, comparators=others, ops=ops) if not isinstance(ops[0], ast.Is | ast.IsNot):
            yield from (made.name for each in (one, *others) for made in file.classes_of(each))
        case ast.ClassDef(name=name, decorator_list=marks) if any("order=True" in ast.unparse(mark) for mark in marks):
            yield name
        case _:
            pass


def _handed_whole(file: TypedFile, node: ast.AST) -> Iterator[str]:
    match node:
        case ast.Call(func=function, args=args) if (asked := ast.unparse(function)) not in _ASKS_WHAT_IT_IS:
            for given in args:
                if isinstance(given, ast.Name | ast.BinOp):
                    yield from (word for word in _names(given) if word[:1].isupper() or word[:2].strip("_").isupper())
                if asked in _SENT_BY:
                    yield from (made.name for made in file.classes_of(given))
        case ast.Subscript(value=ast.Name(id="Ask"), slice=asked_and_answers):
            yield from _names(asked_and_answers)
        case _:
            pass


def _names(node: ast.AST) -> list[str]:
    return _NAME.findall(ast.unparse(node))


def _only_passed_on(
    file: TypedFile,
    modules: Mapping[str, PurePath],
    *,
    calls: Mapping[str, Sequence[_Call]],
    ports: Mapping[str, AbstractSet[str]],
) -> Iterator[str]:
    for name, each in _functions(file):
        function = each.function
        if function.decorator_list or not calls.get(name) or _is_asked_by_a_port(each, ports):
            continue
        one = _the_one_call(function)
        if one is None or any(isinstance(inner, ast.Call) for inner in ast.walk(one.call.func)):
            continue
        call = one.call
        to = file.named(call.func) or ""
        values = [
            ast.unparse(_unwrapped(file, value)) for value in (*call.args, *(named.value for named in call.keywords))
        ]
        given = [one.called.get(value, value) for value in values]
        if sorted(given) == sorted(_inputs(function)) and all(_may_ask(one.path, to, modules) for one in calls[name]):
            yield (
                f"{file.path}:{function.lineno}: passed-on: {function.name} only passes its call on to "
                f"{to.removeprefix('voicewell.')}. Give it the whole job, or have its callers ask there"
            )


def _unwrapped(file: TypedFile, value: ast.expr) -> ast.expr:
    match value:
        case ast.Call(func=kind, args=[ast.Name() as inner], keywords=[]) if any(
            made.is_newtype or made.fullname in _PLAIN_KINDS for made in file.classes_said(kind)
        ):
            return inner
        case _:
            return value


def _made_for_one_ask(file: TypedFile) -> Iterator[str]:
    for made in file.tree.body if _is_ours(file.path) and not stands_in(file.path) else ():
        if isinstance(made, ast.ClassDef) and not made.bases and not made.decorator_list:
            match [each for each in made.body if isinstance(each, ast.FunctionDef | ast.AsyncFunctionDef)]:
                case [ast.FunctionDef(name="__init__") as begins, one] if _only_holds_its_inputs(begins):
                    yield (
                        f"{file.path}:{made.lineno}: shallow: {made.name} only holds what {one.name} needs. Make {one.name} "
                        "a function that is given it"
                    )
                case _:
                    pass


def _only_holds_its_inputs(begins: ast.FunctionDef) -> bool:
    inputs = set(_inputs(begins))
    return all(
        isinstance(step, ast.Assign) and isinstance(step.value, ast.Name) and step.value.id in inputs
        for step in begins.body
    )


def _the_one_call(function: Function) -> _OneCall | None:
    called: dict[str, str] = {}
    last: ast.expr | None = None
    for step in function.body:
        match step:
            case ast.Assign(targets=[ast.Name(id=name)], value=ast.Name() | ast.Attribute() as value) if last is None:
                called[name] = ast.unparse(value)
            case (
                ast.Assign(targets=[ast.Name()], value=done)
                | ast.Return(value=ast.expr() as done)
                | ast.Expr(value=done)
            ) if last is None:
                last = done
            case ast.Return(value=ast.Name()):
                pass
            case _:
                return None
    call = last.value if isinstance(last, ast.Await) else last
    return _OneCall(call, called) if isinstance(call, ast.Call) else None


def _is_asked_by_a_port(each: _Declared, ports: Mapping[str, AbstractSet[str]]) -> bool:
    offers = set[str]() if each.owner is None else {name for name, _ in _members(each.owner)}
    return any(each.function.name in asked and asked <= offers for asked in ports.values())


def _may_ask(asker: PurePath, function: str, modules: Mapping[str, PurePath]) -> bool:
    holders = [function.rsplit(".", up)[0] for up in range(1, function.count(".") + 1)]
    module = next((modules[holder] for holder in holders if holder in modules), None)
    if module is None or asker == module:
        return module is not None
    is_hidden = function.rpartition(".")[2].startswith("_")
    return not is_hidden


def _inputs(function: Function) -> list[str]:
    return [each.arg for each in (*function.args.args, *function.args.kwonlyargs) if each.arg not in {"self", "cls"}]


def _always_the_same(declared: Mapping[str, _Declared], calls: Mapping[str, Sequence[_Call]]) -> Iterator[str]:
    for name, each in declared.items():
        if stands_in(each.path):
            continue
        inputs = _inputs(each.function)
        for place, wanted in enumerate(inputs):
            given = {_given(one.call, wanted, place) for one in calls.get(name, ()) if not _is_only_a_test(one.path)}
            if len(given) == 1 and (same := next(iter(given))) is not None:
                yield (
                    f"{each.path}:{each.function.lineno}: same-input: Every caller but a test gives {each.function.name} {same} as "
                    f"its {wanted}. Settle it inside"
                )


def _given(call: ast.Call, wanted: str, place: int) -> str | None:
    values = [named.value for named in call.keywords if named.arg == wanted] or call.args[place : place + 1]
    match values:
        case [ast.Constant()]:
            return ast.unparse(values[0])
        case [ast.Name(id=name)] if is_a_constant(name):
            return name
        case _:
            return None


def _missing_met_alike(files: Sequence[TypedFile], declared: Mapping[str, _Declared]) -> Iterator[str]:
    met: dict[tuple[str, str], tuple[PurePath, int]] = {}
    for file in files:
        for function in file.nodes:
            if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            for name, does, line in _met_missing(file, function):
                if name not in declared or does in _GOES_NO_FURTHER:
                    continue
                first, at = met.setdefault((name, does), (file.path, line))
                if (first, at) != (file.path, line):
                    yield (
                        f"{file.path}:{line}: met-twice: {first}:{at} meets a missing {name.rpartition('.')[2]} the same "
                        "way. Settle it once, where both ask"
                    )


def _met_missing(file: TypedFile, function: Function) -> Iterator[tuple[str, str, int]]:
    asked = {kept: name for node in ast.walk(function) for kept, name in _answers_kept(file, node)}
    for node, after in _choices(function):
        for test in ast.walk(node.test):
            match test:
                case ast.Compare(
                    left=left, ops=[ast.Is() | ast.IsNot() as is_it], comparators=[ast.Constant(value=None)]
                ):
                    if_missing = isinstance(is_it, ast.Is)
                case ast.UnaryOp(op=ast.Not(), operand=left):
                    if_missing = True
                case _:
                    continue
            kept = left.target.id if isinstance(left, ast.NamedExpr) else ast.unparse(left)
            if kept in asked:
                yield asked[kept], _done_if_missing(node, after, if_missing=if_missing), node.lineno


def _choices(function: Function) -> Iterator[tuple[ast.If | ast.IfExp, Sequence[ast.stmt]]]:
    for node in ast.walk(function):
        if isinstance(node, ast.IfExp):
            yield node, ()
        for block in (block for _, block in ast.iter_fields(node) if isinstance(block, list)):
            yield from ((each, block[place:]) for place, each in enumerate(block, 1) if isinstance(each, ast.If))


def _answers_kept(file: TypedFile, node: ast.AST) -> Iterator[tuple[str, str]]:
    match node:
        case (
            ast.Assign(targets=[ast.Name(id=kept)], value=value) | ast.NamedExpr(target=ast.Name(id=kept), value=value)
        ):
            call = value.value if isinstance(value, ast.Await) else value
            if isinstance(call, ast.Call) and (name := file.named(call.func)) is not None:
                yield kept, name
        case _:
            pass


def _done_if_missing(node: ast.If | ast.IfExp, after: Sequence[ast.stmt], *, if_missing: bool) -> str:
    if isinstance(node, ast.IfExp):
        return f"return {ast.unparse(node.body if if_missing else node.orelse)}"
    if if_missing:
        return "\n".join(map(ast.unparse, node.body))
    goes_on = after if isinstance(node.body[-1], ast.Return | ast.Raise | ast.Continue) else ()
    return "\n".join(map(ast.unparse, node.orelse or goes_on))
