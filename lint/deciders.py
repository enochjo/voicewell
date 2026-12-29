import ast
from collections.abc import Iterator, Mapping
from collections.abc import Set as AbstractSet

from lint.breach import Breach
from lint.machines import machines_in
from lint.typed import Function, TypedFile, functions_by_name
from lint.unions import Classes, is_a_record

_DECIDE = ("voicewell.session.conversation", "voicewell.session.taps")
_ONLY_WORK_THINGS_OUT = frozenset(
    {
        *("array", "bisect", "collections", "dataclasses", "datetime", "decimal", "enum", "fractions", "functools"),
        *("heapq", "itertools", "json", "logging", "math", "numpy", "re", "statistics", "string", "textwrap", "typing"),
        *("typing_extensions", "unicodedata", "voicewell"),
    }
)
_REACHES_OUT = frozenset(
    {
        *("asyncio", "concurrent", "ftplib", "glob", "http", "httpx2", "importlib", "io", "multiprocessing", "os"),
        *("pathlib", "platform", "queue", "random", "sched", "secrets", "select", "selectors", "shutil", "signal"),
        *("smtplib", "socket", "sqlite3", "ssl", "starlette", "subprocess", "sys", "tempfile", "threading", "time"),
        *("urllib", "uuid", "uvicorn", "websockets"),
    }
)
_REACHES_OUT_IN = frozenset(
    {
        *("datetime.date.today", "datetime.datetime.now", "datetime.datetime.today", "datetime.datetime.utcnow"),
        *("numpy.fromfile", "numpy.load", "numpy.random", "numpy.save", "torch.load", "torch.normal", "torch.rand"),
        *("torch.randint", "torch.randn", "torch.randperm", "torch.save"),
    }
)
_BUILT_IN = frozenset({"__import__", "breakpoint", "eval", "exec", "input", "open", "print"})
_INSTEAD = "Ask for it through a port, as Asks does, and be told the answer"


def deciders_that_reach_out(classes: Classes) -> Iterator[Breach]:
    files = {file.module: file for file in classes.files}
    functions = functions_by_name(classes.files)
    homes = {machine.home for machine in machines_in(classes) if files[machine.home].path.parts[0] == "src"}
    deciders = {*_DECIDE, *homes} & files.keys()
    reached = {name for name, (file, _) in functions.items() if file.module in deciders}
    to_follow = list(reached)
    while to_follow:
        file, function = functions[to_follow.pop()]
        found = {name for node in ast.walk(function) for name in _asked_by(file, node, functions)}
        deciders |= {name for node in ast.walk(function) for name in _keepers_made(file, node, classes)}
        new = found | {name for name, (file, _) in functions.items() if file.module in deciders}
        to_follow += new - reached
        reached |= new
    for module in sorted(deciders):
        yield from _reaches_out(files[module])
    for name in sorted(reached):
        file, function = functions[name]
        if file.module not in deciders:
            yield from _is_led_outside(file, function, name)


def _asked_by(file: TypedFile, node: ast.AST, functions: Mapping[str, object]) -> Iterator[str]:
    names = list[str]()
    if isinstance(node, ast.Name | ast.Attribute):
        names += [file.asked(node), file.full_name(node)]
        names += [f"{made.fullname}.{step}" for made in file.classes_said(node) for step in made.names if "__" in step]
    if isinstance(node, ast.Attribute):
        names += [f"{base.fullname}.{node.attr}" for made in file.classes_of(node.value) for base in made.mro]
    yield from (name for name in names if name in functions)


def _keepers_made(file: TypedFile, node: ast.AST, classes: Classes) -> Iterator[str]:
    if isinstance(node, ast.Call):
        for made in file.classes_said(node.func):
            is_a_keeper = made.fullname in classes.ours and not is_a_record(made)
            if is_a_keeper and _program(made.module_name) == _program(file.module):
                yield made.module_name


def _program(module: str) -> list[str]:
    return module.split(".")[:2]


def _imported(file: TypedFile) -> dict[str, tuple[str, int]]:
    found: dict[str, tuple[str, int]] = {}
    for node in file.nodes:
        if isinstance(node, ast.Import):
            for one in node.names:
                first = one.name.partition(".")[0]
                found[one.asname or first] = (one.name if one.asname else first, node.lineno)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found |= {one.asname or one.name: (f"{node.module}.{one.name}", node.lineno) for one in node.names}
    return found


def _reaches_out(file: TypedFile) -> Iterator[Breach]:
    imported = _imported(file)
    for module, line in dict.fromkeys(imported.values()):
        if module.partition(".")[0] not in _ONLY_WORK_THINGS_OUT:
            says = f"This decides, and {module} waits, draws luck or touches the machine"
            yield _breach(file, line, about=module, says=says)
    for node in file.nodes:
        if isinstance(node, ast.Await | ast.AsyncFor | ast.AsyncWith):
            says = "This decides, and waits halfway, while others change things"
            yield _breach(file, node.lineno, about="await", says=says)
        for said, line in _outside(file, node, imported=imported, banned=_REACHES_OUT_IN):
            says = f"This decides, and {said} isn't worked out from what it is told"
            yield _breach(file, line, about=said, says=says)


def _is_led_outside(file: TypedFile, function: Function, name: str) -> Iterator[Breach]:
    imported = _imported(file)
    for node in ast.walk(function):
        for said, line in _outside(file, node, imported=imported, banned=_REACHES_OUT | _REACHES_OUT_IN):
            says = f"What decides on a session asks {name}, and that reaches {said}"
            yield _breach(file, line, about=name, says=says)


def _outside(
    file: TypedFile, node: ast.AST, *, imported: Mapping[str, tuple[str, int]], banned: AbstractSet[str]
) -> Iterator[tuple[str, int]]:
    if isinstance(node, ast.Name) and node.id in _BUILT_IN and node.id not in imported:
        yield node.id, node.lineno
    if isinstance(node, ast.Name | ast.Attribute):
        first, _, rest = ast.unparse(node).partition(".")
        whole = f"{imported[first][0]}.{rest}".rstrip(".") if first in imported else ""
        is_outermost = not isinstance(file.holders.get(node), ast.Attribute)
        if is_outermost and any(whole == one or whole.startswith(f"{one}.") for one in banned):
            yield whole, node.lineno


def _breach(file: TypedFile, line: int, *, about: str, says: str) -> Breach:
    return Breach("deciders", file.path, line, f"{file.module}: {about}", f"{says}. {_INSTEAD}")
