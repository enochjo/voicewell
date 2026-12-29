import ast
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet

from mypy.nodes import FuncDef, TypeInfo
from mypy.subtypes import is_subtype
from mypy.types import Instance, NoneType, Type
from mypy.typevars import fill_typevars

from lint.breach import Breach
from lint.reached import imported_into
from lint.rules import is_test, stands_in
from lint.typed import FUNCTIONS, TypedFile, values_in
from lint.unions import answer_of, fields_of, is_a_record

_BESIDE = frozenset({"adapter.py", "fake.py"})
_WAIT_ON_THE_NET = ("boto3", "huggingface_hub", "requests", "socket", "urllib")
_CHANGES = "changing"


def ports_misused(files: Sequence[TypedFile]) -> Iterator[Breach]:
    ports = _ports(files)
    yield from _stand_ins(files, ports)
    yield from _asked_at_once(files, ports)
    for file in files:
        if file.path.name == "fake.py":
            yield from _fakes_wrongly(file, files)
        if not is_test(file.path) and file.path.parts[0] == "src":
            yield from _may_be_missing(file, ports)
        for node in file.nodes if not is_test(file.path) else ():
            yield from _asks_which(file, node)


def _ports(files: Sequence[TypedFile]) -> dict[str, TypeInfo]:
    reaching = {
        file.module.rpartition(".")[0]: [made for made in file.classes.values() if not is_a_record(made)]
        for file in files
        if file.path.name == "adapter.py"
    }
    return {
        made.fullname: made
        for file in files
        for made in file.classes.values()
        if made.is_protocol
        and _offered(made)
        and any(_offered(made) <= _offered(each) for each in reaching.get(made.module_name, ()))
    }


def _offered(made: TypeInfo) -> set[str]:
    return {name for base in made.mro[:-1] for name in base.names if not name.startswith("_") and "-" not in name}


def _stand_ins(files: Sequence[TypedFile], ports: Mapping[str, TypeInfo]) -> Iterator[Breach]:
    standing = dict[tuple[str, str], str]()
    made_up = {made.fullname for file in files if file.path.name == "fake.py" for made in file.classes.values()}
    for file in files:
        for line, made in file.classes.items():
            bases = {base.fullname for base in made.mro[1:]}
            if file.path.name != "fake.py" and (changed := sorted(bases & made_up)):
                says = f"{made.name} changes what {_short(changed[0])} does, away from it. Give {_short(changed[0])} what this needs"
                yield Breach("ports", file.path, line, made.fullname, says)
            for port in () if made.is_protocol or is_a_record(made) else _stood_in_for(made, ports):
                is_beside = file.path.name in _BESIDE and file.module.rpartition(".")[0] == port.module_name
                first = standing.setdefault((port.fullname, file.path.name), made.fullname) if is_beside else ""
                if first != made.fullname:
                    says = (
                        f"{made.name} is one more stand-in for {port.name}, whose adapter and one fake are in {port.module_name}. "
                        "Give one of those what this needs"
                    )
                    yield Breach("ports", file.path, line, made.fullname, says)


def _stood_in_for(made: TypeInfo, ports: Mapping[str, TypeInfo]) -> list[TypeInfo]:
    offered, held = _offered(made), fill_typevars(made)
    return [port for port in ports.values() if _offered(port) <= offered and _can_stand_for(held, port)]


def _can_stand_for(held: Type, port: TypeInfo) -> bool:
    return bool(port.type_vars) or is_subtype(held, fill_typevars(port))


def _short(name: str) -> str:
    return name.rpartition(".")[2]


def _fakes_wrongly(file: TypedFile, files: Sequence[TypedFile]) -> Iterator[Breach]:
    if not any(each.path == file.path.with_name("adapter.py") for each in files):
        says = "Nothing outside is reached here, so there is nothing to fake. Play the real thing"
        yield Breach("ports", file.path, 1, file.module, says)
    for node in file.nodes:
        match node:
            case (
                ast.AugAssign(target=ast.Attribute(value=ast.Name(id="self"), attr=kept), value=ast.Constant(value=1))
                | ast.Call(
                    func=ast.Attribute(value=ast.Attribute(value=ast.Name(id="self"), attr=kept), attr="append"),
                    args=[ast.Constant()],
                )
            ) if not kept.startswith("_"):
                says = (
                    f"{kept} says which calls were made, which nobody outside can see. Keep what came of them, as the real thing "
                    "would"
                )
                yield Breach("ports", file.path, node.lineno, f"{file.module}: {kept}", says)
            case _:
                pass


def _may_be_missing(file: TypedFile, ports: Mapping[str, TypeInfo]) -> Iterator[Breach]:
    asked = [
        (held, line)
        for (line, _), signature in file.signatures.items()
        for held in (*signature.arg_types, answer_of(signature))
    ]
    held_in_records = [
        (held, line) for line, made in file.classes.items() if is_a_record(made) for held in fields_of(made).values()
    ]
    for held, line in (*asked, *held_in_records):
        if (port := _port_or_none(held, ports)) is not None:
            says = (
                f"The {port} may be missing here, so every ask of it has two endings. Hand in its adapter or its fake, always, "
                "and have a fake say what it leaves out"
            )
            yield Breach("ports", file.path, line, f"{file.module}: {port}", says)


def _port_or_none(held: Type, ports: Mapping[str, TypeInfo]) -> str | None:
    values = list(values_in(held))
    named = [value.type.name for value in values if isinstance(value, Instance) and value.type.fullname in ports]
    return named[0] if named and any(isinstance(value, NoneType) for value in values) else None


def _asks_which(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    match node:
        case ast.Call(func=ast.Name(id="isinstance" | "issubclass"), args=[_, which]):
            asked: ast.expr | None = which
        case ast.MatchClass(cls=which) | ast.Compare(left=ast.Call(func=ast.Name(id="type")), comparators=[which]):
            asked = which
        case _:
            asked = None
    parts = [part for part in ast.walk(asked) if isinstance(part, ast.expr)] if asked is not None else []
    beside = {
        made.name
        for part in parts
        for made in file.classes_said(part)
        if made.module_name.endswith((".adapter", ".fake")) and not is_a_record(made) and not _is_a_failure(made)
    }
    if beside and file.path.name not in _BESIDE and not stands_in(file.path):
        says = f"This asks whether it was given {' or '.join(sorted(beside))}. Ask the port for what it needs, whichever it was given"
        yield Breach("ports", file.path, getattr(node, "lineno", 1), f"{file.module}: {min(beside)}", says)


def _is_a_failure(made: TypeInfo) -> bool:
    return any(base.fullname == "builtins.BaseException" for base in made.mro)


def _asked_at_once(files: Sequence[TypedFile], ports: Mapping[str, TypeInfo]) -> Iterator[Breach]:
    slow = {f"{port}.{name}" for port in _that_wait_on_the_net(files, ports) for name in _asks_of(ports[port])}
    functions = [(file, function) for file in files for function in file.nodes if isinstance(function, ast.FunctionDef)]
    grown = bool(slow)
    while grown:
        waits = {
            _whole_name(file, function)
            for file, function in functions
            if not is_test(file.path) and any(True for _ in _slow_asks(file, function, slow))
        }
        grown = not waits <= slow
        slow |= waits
    for file in (each for each in files if not stands_in(each.path)):
        for node in file.nodes:
            is_a_change = isinstance(node, ast.With) and any(_opens_a_change(item) for item in node.items)
            if isinstance(node, ast.AsyncFunctionDef) or is_a_change:
                for ask in _slow_asks(file, node, slow):
                    meanwhile = "the database stays locked" if is_a_change else "everyone else waits"
                    says = (
                        f"{ast.unparse(ask.func)} waits on the network, and {meanwhile} until it answers. Ask it on a thread, with "
                        "asyncio.to_thread, outside any `changing` block"
                    )
                    yield Breach("ports", file.path, ask.lineno, f"{file.module}: {ast.unparse(ask.func)}", says)


def _that_wait_on_the_net(files: Sequence[TypedFile], ports: Mapping[str, TypeInfo]) -> set[str]:
    homes = {
        file.module.rpartition(".")[0]
        for file in files
        if file.path.name == "adapter.py"
        and any(name.partition(".")[0] in _WAIT_ON_THE_NET for name, _ in imported_into(file).values())
    }
    return {name for name, port in ports.items() if port.module_name in homes}


def _asks_of(port: TypeInfo) -> list[str]:
    return [name for name, kept in port.names.items() if isinstance(kept.node, FuncDef) and not kept.node.is_coroutine]


def _opens_a_change(item: ast.withitem) -> bool:
    opened = item.context_expr
    return isinstance(opened, ast.Call) and isinstance(opened.func, ast.Attribute) and opened.func.attr == _CHANGES


def _slow_asks(file: TypedFile, within: ast.AST, slow: AbstractSet[str]) -> Iterator[ast.Call]:
    for inner in ast.iter_child_nodes(within):
        if isinstance(inner, FUNCTIONS):
            continue
        if isinstance(inner, ast.Call) and file.asked(inner.func) in slow:
            yield inner
        yield from _slow_asks(file, inner, slow)


def _whole_name(file: TypedFile, function: ast.FunctionDef) -> str:
    holder = file.holders.get(function)
    return (
        f"{file.module}.{holder.name}.{function.name}"
        if isinstance(holder, ast.ClassDef)
        else f"{file.module}.{function.name}"
    )
