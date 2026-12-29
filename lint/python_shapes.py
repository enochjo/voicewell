import ast
import itertools
import re
import unicodedata
from collections.abc import Collection, Iterator, Mapping
from pathlib import PurePath

_CONSTANT = re.compile(r"[A-Z][A-Z\d_]*")
_MODULE_IN_A_SCRIPT = re.compile(r"\b(?:from|import)\s+([\w.]+)|\b(\w+(?:\.\w+)+)")
_WORD = re.compile(r"\w+")
_ITS_OWN_LOGGER = "logging.getLogger(__name__)"
_CALLED_BY_NAME = frozenset({"main", "MEMORY_MB"})
_LENGTHS_OF_TIME = ("_WITHIN", "_AFTER", "_EVERY", "_FOR")
_STANDS_IN = frozenset({"adapter.py", "fake.py"})
_LANGUAGES = PurePath("src/voicewell/shared/languages.py")
_FAKED = PurePath("src/voicewell/faked_voicewell")
_READS_SAVED = "read_any_version"
_FEWEST_LISTED = 3
_WORD_OF_A_NAME = re.compile(r"[a-z]+|[A-Z][a-z]*")
_DOES_ANYTHING = frozenset({"do", "execute", "handle", "handler", "helper", "manage", "manager", "perform", "process"})
_SAYS_NOTHING = frozenset(
    {
        *("content", "data", "do", "execute", "handle", "handler", "helper", "info", "item", "items", "manage"),
        *("manager", "object", "perform", "process", "processor", "result", "results", "stuff", "temp", "thing"),
        *("things", "tmp", "update", "util", "utils", "value", "values", "wrapper"),
    }
)
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def misshapes(
    python: Mapping[PurePath, str], *, others: Mapping[PurePath, str], tests: Collection[PurePath]
) -> Iterator[str]:
    trees = {path: ast.parse(body) for path, body in python.items()}
    shipped = {path: tree for path, tree in trees.items() if path not in tests}
    fakes = {path: tree for path, tree in trees.items() if path.name in _STANDS_IN}
    yield from _names_only_their_own_file_uses({**shipped, **fakes}, trees=trees, others=others)
    yield from _constants_kept_twice(trees)
    yield from _second_fakes(trees, tests)
    yield from _ids_as_plain_values(trees)
    saved = _saved_records(trees)
    for path, tree in shipped.items():
        yield from _left_out_inputs(path, tree)
        yield from _left_out_of_any(path, tree)
        yield from _left_out_fields(path, tree, saved)
        yield from _fields_listed_by_hand(path, tree)
        yield from _lengths_without_a_unit(path, tree)
        yield from _named_for_nothing(path, tree)
        if path != _LANGUAGES and not path.is_relative_to(_FAKED):
            yield from _marks_of_languages(path, tree)


def _constants(tree: ast.Module) -> Iterator[tuple[str, int, ast.expr]]:
    for node in tree.body:
        match node:
            case (
                ast.Assign(targets=[ast.Name(id=name)], value=value)
                | ast.AnnAssign(target=ast.Name(id=name), value=ast.expr() as value)
            ) if _CONSTANT.fullmatch(name.lstrip("_")):
                yield name, node.lineno, value
            case _:
                pass


def _names_only_their_own_file_uses(
    offering: Mapping[PurePath, ast.Module], *, trees: Mapping[PurePath, ast.Module], others: Mapping[PurePath, str]
) -> Iterator[str]:
    used = {name for tree in trees.values() for name in _names_taken_from_others(tree)}
    for body in others.values():
        modules = {one or other for one, other in _MODULE_IN_A_SCRIPT.findall(body)}
        used.update(itertools.product(modules, _WORD.findall(body)))
    for path, tree in offering.items():
        ways = _ways_to_import(path)
        taken = {name for module, name in used if module in ways}
        for name, line in (*_offered(tree), *_types_nothing_offered_shows(tree, taken)):
            if name not in taken:
                yield f"{path}:{line}: hidden: No other file uses {name}. Name it _{name}"


def _ways_to_import(path: PurePath) -> list[str]:
    parts = path.parent.parts if path.name == "__init__.py" else (*path.parent.parts, path.stem)
    return [".".join(parts[start:]) for start in range(len(parts))]


def _offered(tree: ast.Module) -> Iterator[tuple[str, int]]:
    for node in tree.body:
        match node:
            case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) | ast.AnnAssign(target=ast.Name(id=name)):
                named = [name]
            case ast.Assign(value=value) if ast.unparse(value) == _ITS_OWN_LOGGER:
                named = []
            case ast.Assign(targets=targets):
                named = [each.id for target in targets for each in ast.walk(target) if isinstance(each, ast.Name)]
            case _:
                named = []
        for name in named:
            if not name.startswith(("_", "pytest_")) and name not in _CALLED_BY_NAME:
                yield name, node.lineno


def _types_nothing_offered_shows(tree: ast.Module, taken: Collection[str]) -> Iterator[tuple[str, int]]:
    declared = {name: node for node in tree.body for name in _declared(node)}
    saved = {
        name
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and ast.unparse(node.func) == _READS_SAVED
        for name in _named_in(node)
    }
    shown: set[str] = set()
    looked_at = [name for name in declared if name in taken or name in saved]
    while looked_at:
        name = looked_at.pop()
        if name not in shown:
            shown.add(name)
            looked_at.extend(_shown_by(declared[name]) & declared.keys())
    for name, node in declared.items():
        if isinstance(node, ast.ClassDef | ast.TypeAlias) and not name.startswith("_") and name not in shown:
            yield name, node.lineno


def _declared(node: ast.stmt) -> list[str]:
    match node:
        case ast.ClassDef(name=name) | ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name):
            return [name]
        case ast.TypeAlias(name=ast.Name(id=name)) | ast.AnnAssign(target=ast.Name(id=name)):
            return [name]
        case ast.Assign(targets=targets):
            return [target.id for target in targets if isinstance(target, ast.Name)]
        case _:
            return []


def _shown_by(node: ast.stmt) -> set[str]:
    match node:
        case ast.FunctionDef(args=args, returns=returns) | ast.AsyncFunctionDef(args=args, returns=returns):
            return _named_in(args) | (_named_in(returns) if returns else set())
        case ast.ClassDef(bases=bases, body=body):
            seen = [each for each in body if not any(_is_hidden(name) for name in _declared(each))]
            return set().union(*map(_named_in, bases), *map(_shown_by, seen))
        case _:
            return _named_in(node)


def _is_hidden(name: str) -> bool:
    return name.startswith("_") and not name.endswith("__")


def _named_in(node: ast.AST) -> set[str]:
    names = {each.id for each in ast.walk(node) if isinstance(each, ast.Name)}
    quoted = [each.value for each in ast.walk(node) if isinstance(each, ast.Constant) and isinstance(each.value, str)]
    return names.union(*map(_WORD.findall, quoted))


def _names_taken_from_others(tree: ast.Module) -> Iterator[tuple[str, str]]:
    modules = {}
    for node in ast.walk(tree):
        match node:
            case ast.ImportFrom(module=str(module), names=names):
                for each in names:
                    yield module, each.name
                    modules[each.asname or each.name] = f"{module}.{each.name}"
            case ast.Import(names=names):
                modules.update({each.asname or each.name: each.name for each in names})
            case _:
                pass
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and (read_from := ast.unparse(node.value)) in modules:
            yield modules[read_from], node.attr


def _fields_listed_by_hand(path: PurePath, tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict) and len(node.keys) >= _FEWEST_LISTED:
            listed = [ast.unparse(key) if key else "" for key in node.keys]
            if listed == [repr(ast.unparse(value).removeprefix("self.")) for value in node.values] and all(
                isinstance(value, ast.Attribute) for value in node.values
            ):
                yield f"{path}:{node.lineno}: fields: A field added later is forgotten here. Call dataclasses.asdict"


def _lengths_without_a_unit(path: PurePath, tree: ast.Module) -> Iterator[str]:
    for name, line, value in _constants(tree):
        is_a_number = isinstance(value, ast.Constant) and isinstance(value.value, int | float)
        if is_a_number and name.endswith(_LENGTHS_OF_TIME):
            yield f"{path}:{line}: units: {name} doesn't say its unit. Make it a timedelta, or end its name in _SECONDS"


def _named_for_nothing(path: PurePath, tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            words = [word.lower() for word in _WORD_OF_A_NAME.findall(node.name)]
            if _SAYS_NOTHING.issuperset(words) and (len(words) > 1 or _DOES_ANYTHING.issuperset(words)):
                yield f"{path}:{node.lineno}: names: {node.name} says nothing of what this does. Name it for its job"


def _constants_kept_twice(trees: Mapping[PurePath, ast.Module]) -> Iterator[str]:
    first: dict[tuple[str, str], tuple[PurePath, int]] = {}
    for path, tree in trees.items():
        for name, line, value in _constants(tree):
            kept = first.setdefault((name.lstrip("_"), ast.dump(value)), (path, line))
            if kept[0] != path:
                yield f"{path}:{line}: names: {kept[0]}:{kept[1]} keeps the same {name}. If both are one fact, keep it in one. If not, name each for its own job"


def _second_fakes(trees: Mapping[PurePath, ast.Module], tests: Collection[PurePath]) -> Iterator[str]:
    ports = _faked_ports(trees)
    fakes = {fake.name for path, tree in trees.items() if path.name in _STANDS_IN for fake in _classes(tree)}
    made_in_tests = [(path, made) for path in tests if path.name not in _STANDS_IN for made in _classes(trees[path])]
    for path, made in made_in_tests:
        bases = set(map(ast.unparse, made.bases))
        stands_for = sorted(bases & fakes) or [port for port, asked in ports.items() if asked <= _asked_of(made)]
        if "Protocol" not in bases and stands_for:
            yield (
                f"{path}:{made.lineno}: fakes: {made.name} is a second stand-in for {' and '.join(stands_for)}. "
                "Give the port's one fake what this needs"
            )


def _faked_ports(trees: Mapping[PurePath, ast.Module]) -> dict[str, set[str]]:
    return {
        port.name: _asked_of(port)
        for path, tree in trees.items()
        if path.parent / "fake.py" in trees
        for port in _classes(tree)
        if "Protocol" in map(ast.unparse, port.bases) and _asked_of(port)
    }


def _ids_as_plain_values(trees: Mapping[PurePath, ast.Module]) -> Iterator[str]:
    ids = {name: made for tree in trees.values() for name, made in _id_types(tree)}
    for path, tree in trees.items():
        for name, hint, line in _annotated(tree):
            for spelled, (id_type, plain) in ids.items():
                if f"_{name}".endswith(f"_{spelled}") and plain in ast.unparse(hint).split(" | "):
                    yield f"{path}:{line}: ids: {name} is a {id_type}, and as {plain} another could take its place. Say so"


def _id_types(tree: ast.Module) -> Iterator[tuple[str, tuple[str, str]]]:
    for node in tree.body:
        match node:
            case ast.Assign(value=ast.Call(func=ast.Name(id="NewType"), args=[ast.Constant(value=str(name)), plain])):
                yield re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower(), (name, ast.unparse(plain))
            case _:
                pass


def _annotated(tree: ast.Module) -> Iterator[tuple[str, ast.expr, int]]:
    for node in ast.walk(tree):
        match node:
            case (
                ast.arg(arg=name, annotation=ast.expr() as hint)
                | ast.AnnAssign(target=ast.Name(id=name), annotation=hint)
            ):
                yield name, hint, node.lineno
            case _:
                pass


def _classes(tree: ast.Module) -> list[ast.ClassDef]:
    return [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]


def _asked_of(made: ast.ClassDef) -> set[str]:
    return {each.name for each in made.body if isinstance(each, _FUNCTIONS) and not each.name.startswith("_")}


def _left_out_inputs(path: PurePath, tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        if not isinstance(node, _FUNCTIONS) or _is_override(node):
            continue
        for default in filter(None, (*node.args.defaults, *node.args.kw_defaults)):
            yield (
                f"{path}:{default.lineno}: inputs: {node.name} settles this when a caller leaves it out, and nothing "
                "there says so. Require it, or write two functions"
            )


def _left_out_of_any(path: PurePath, tree: ast.Module) -> Iterator[str]:
    for function in (node for node in ast.walk(tree) if isinstance(node, _FUNCTIONS)):
        any_number = {each.arg for each in (function.args.vararg, function.args.kwarg) if each is not None}
        for node in ast.walk(function):
            for name in _asked_whether_given(node) & any_number:
                yield (
                    f"{path}:{function.lineno}: inputs: {function.name} settles what {name} is when a caller leaves it out, and "
                    "nothing there says so. Name each input it needs"
                )


def _asked_whether_given(node: ast.AST) -> set[str]:
    match node:
        case (
            ast.If(test=ast.Name(id=name))
            | ast.IfExp(test=ast.Name(id=name))
            | ast.UnaryOp(op=ast.Not(), operand=ast.Name(id=name))
            | ast.Subscript(value=ast.Name(id=name))
            | ast.Call(func=ast.Name(id="len" | "iter" | "bool"), args=[ast.Name(id=name)])
            | ast.Call(func=ast.Attribute(value=ast.Name(id=name), attr="get" | "pop" | "setdefault"))
            | ast.Compare(left=ast.Name(id=name))
        ):
            return {name}
        case ast.BoolOp(values=values):
            return {each.id for each in values if isinstance(each, ast.Name)}
        case _:
            return set()


def _left_out_fields(path: PurePath, tree: ast.Module, saved: Collection[str]) -> Iterator[str]:
    for record in _classes(tree):
        if record.name in saved or not any("dataclass" in ast.unparse(marked) for marked in record.decorator_list):
            continue
        for field in record.body:
            if isinstance(field, ast.AnnAssign) and field.value is not None and _is_a_default(field.value):
                yield (
                    f"{path}:{field.lineno}: inputs: {record.name} settles {ast.unparse(field.target)} when whoever makes "
                    "it leaves it out, and nothing there says so. Require it"
                )


def _is_a_default(value: ast.expr) -> bool:
    if isinstance(value, ast.Call) and ast.unparse(value.func).rpartition(".")[2] == "field":
        return any(given.arg in {"default", "default_factory"} for given in value.keywords)
    return True


def _saved_records(trees: Mapping[PurePath, ast.Module]) -> set[str]:
    types = {
        name: node
        for tree in trees.values()
        for node in tree.body
        if isinstance(node, ast.ClassDef | ast.TypeAlias)
        for name in _declared(node)
    }
    reads = [node for tree in trees.values() for node in ast.walk(tree) if isinstance(node, ast.Call)]
    looked_at = [name for node in reads if ast.unparse(node.func) == _READS_SAVED for name in _named_in(node.args[1])]
    saved: set[str] = set()
    while looked_at:
        name = looked_at.pop()
        if name in types and name not in saved:
            saved.add(name)
            looked_at.extend(_held_by(types[name]))
    return saved


def _held_by(node: ast.ClassDef | ast.TypeAlias) -> set[str]:
    if isinstance(node, ast.TypeAlias):
        return _named_in(node.value)
    hints = [field.annotation for field in node.body if isinstance(field, ast.AnnAssign)]
    return set().union(*map(_named_in, (*node.bases, *hints)))


def _is_override(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(ast.unparse(marked).rpartition(".")[2] == "override" for marked in function.decorator_list)


def _marks_of_languages(path: PurePath, tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            marks = {mark for mark in node.value if not mark.isascii() and unicodedata.category(mark) == "Po"}
            if len(marks) > 1:
                yield (
                    f"{path}:{node.lineno}: languages: This lists the marks of some languages, and misses the others'. "
                    r"Match them by a Unicode property, such as \p{Terminal_Punctuation}"
                )
