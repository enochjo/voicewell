import ast
from collections.abc import Iterator, Sequence

from lint.breach import Breach
from lint.rules import stands_in
from lint.typed import TypedFile

_NAMES = frozenset({"__import__", "delattr", "globals", "hasattr", "locals", "setattr", "vars"})
_MODULES = frozenset(
    {
        "builtins",
        "copyreg",
        "ctypes",
        "gc",
        "importlib",
        "inspect",
        "marshal",
        "operator",
        "pickle",
        "runpy",
        "shelve",
        "sys.modules",
    }
)
_ONLY_TELL = frozenset({"__file__", "__getitem__", "__name__", "__qualname__", "__supertype__", "__value__"})
_ACT_WHEN_SET = frozenset(
    {
        "__delattr__",
        "__delete__",
        "__delitem__",
        "__getattribute__",
        "__set__",
        "__setattr__",
        "__setitem__",
        "__getattr__",
    }
)
_SETS = frozenset({"deleter", "setter"})
_INSTEAD = "Name what you mean, so that what may change it can be read"


def back_doors(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        if file.path.parts[0] != "src":
            continue
        for node in file.nodes:
            for said, says in _doors(file, node):
                line = getattr(node, "lineno", 1)
                yield Breach("back-doors", file.path, line, f"{file.module}: {said}", says)


def _doors(file: TypedFile, node: ast.AST) -> Iterator[tuple[str, str]]:
    match node:
        case ast.Name(id=name) if name in _NAMES:
            yield name, f"{name} reaches past what a class or a module offers. {_INSTEAD}"
        case ast.Attribute(attr=name) if _is_inner(name) and not _is_the_first_step_of_a_subclass(file, node):
            yield name, f"{name} reaches inside what Python keeps to itself. {_INSTEAD}"
        case ast.Constant(value=str(name)) if _is_inner(name) and isinstance(file.holders.get(node), ast.Call):
            yield name, f"{name} reaches inside what Python keeps to itself. {_INSTEAD}"
        case ast.TypeVar(name=name, bound=ast.Tuple()):
            yield (
                name,
                f"mypy keeps no types of what is inside a function of {name}, so no check reads it. Bound it: {name}: A | B",
            )
        case ast.ClassDef():
            yield from _acts_when_set(node)
        case ast.Call(func=ast.Name(id="getattr")) if not stands_in(file.path):
            yield ast.unparse(node), f"This reads whatever has a name worked out here. {_INSTEAD}"
        case ast.Call():
            yield from _called_by_name(node)
        case _:
            yield from () if stands_in(file.path) else _found_by_name(node)


def _found_by_name(node: ast.AST) -> Iterator[tuple[str, str]]:
    modules = list[str]()
    if isinstance(node, ast.Import):
        modules = [one.name for one in node.names]
    elif isinstance(node, ast.ImportFrom) and node.module is not None:
        modules = [node.module, *(f"{node.module}.{one.name}" for one in node.names)]
    elif isinstance(node, ast.Attribute):
        modules = [ast.unparse(node)]
    for module in modules:
        if module in _MODULES or module.partition(".")[0] in _MODULES:
            yield module, f"{module} reaches things by their name or their place in memory. {_INSTEAD}"


def _called_by_name(call: ast.Call) -> Iterator[tuple[str, str]]:
    match call:
        case ast.Call(func=ast.Name(id="property"), args=[_, _, *_]):
            yield "property", "This property changes something when it is set. Write a method that says what happens"
        case ast.Call(func=ast.Call(func=ast.Name(id="getattr"))):
            yield "getattr", f"This calls what getattr finds, so nothing says what runs. {_INSTEAD}"
        case _:
            pass


def _is_inner(name: str) -> bool:
    return name.startswith("__") and name.endswith("__") and len(name) > len("____") and name not in _ONLY_TELL


def _is_the_first_step_of_a_subclass(file: TypedFile, node: ast.Attribute) -> bool:
    is_super = isinstance(node.value, ast.Call) and ast.unparse(node.value) == "super()"
    within = next((each for each in file.around(node) if isinstance(each, ast.FunctionDef)), None)
    return is_super and within is not None and node.attr == within.name == "__init__"


def _acts_when_set(made: ast.ClassDef) -> Iterator[tuple[str, str]]:
    for method in (each for each in made.body if isinstance(each, ast.FunctionDef)):
        marks = {mark.attr for mark in method.decorator_list if isinstance(mark, ast.Attribute)}
        if marks & _SETS or method.name in _ACT_WHEN_SET:
            says = f"{method.name} of {made.name} runs when something is set, which reads as if nothing did"
            yield f"{made.name}.{method.name}", f"{says}. Write a method that says what happens"
