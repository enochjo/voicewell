"""The shape check: fails, printing what is wrong, when a test or anything kept for tests isn't named as a seam's test
file, so its test runner would miss it, a folder offers a name nothing outside it imports, or misses one that something
does, a file imports a private name, or a file directly in scripts/ is no command."""

import ast
import os
import re
import sys
from pathlib import Path

from checkout import ROOT, SEAM_TEST, kept_files

TEST_FOLDERS = {"tests", "test", "__tests__"}
TEST_FILE_NAME = re.compile(r"^(test_.*\.py|.*_test\.py|conftest\.py|.*\.(test|spec)\.[cm]?[jt]sx?)$")
SCRIPT_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs"}
TEST_LIBRARY_IMPORT = re.compile(r"""(from|import|require\()\s*['"]vitest['"]""")


def looks_like_a_test(path: str) -> bool:
    """A test file by its name or folder, or a file that uses a test library."""
    file = Path(path)
    if TEST_FILE_NAME.match(file.name) or TEST_FOLDERS.intersection(file.parts[:-1]):
        return True
    if file.suffix == ".py" and file.parts[0] == "src":
        # pytest runs only files named as tests, so a test function elsewhere never runs; using pytest is what shows one.
        tree = ast.parse((ROOT / file).read_text(), filename=path)
        return any(
            isinstance(node, ast.Import | ast.ImportFrom) and "pytest" in imported_modules(node)
            for node in ast.walk(tree)
        )
    # A tool's config file, such as vitest.config.ts, names its test library without being a test.
    if file.suffix in SCRIPT_SUFFIXES and ".config." not in file.name:
        return bool(TEST_LIBRARY_IMPORT.search((ROOT / file).read_text()))
    return False


def imported_modules(node: ast.Import | ast.ImportFrom) -> list[str]:
    """Each module an import statement reaches: `from a import b` reaches a, and a.b too when b is a module."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    module = node.module or ""
    submodules = [f"{module}.{alias.name}" for alias in node.names if is_module(f"{module}.{alias.name}")]
    return submodules or [module]


def is_module(dotted: str) -> bool:
    if not dotted.startswith("voicewell"):
        return False
    path = ROOT / "src" / Path(*dotted.split("."))
    # Named exactly, since the Mac's disk would also find conditions.py for CONDITIONS.
    return path.parent.is_dir() and bool({path.name, f"{path.name}.py"} & {one.name for one in path.parent.iterdir()})


def offered_names(init: Path) -> set[str]:
    """What a folder's `__init__.py` offers: its `__all__`, or else every public name it defines."""
    tree = ast.parse(init.read_text(), filename=str(init))
    offered: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Assign | ast.AnnAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = {target.id for target in targets if isinstance(target, ast.Name)}
            if "__all__" in names and isinstance(node.value, ast.List | ast.Tuple):
                return {
                    item.value
                    for item in node.value.elts
                    if isinstance(item, ast.Constant) and isinstance(item.value, str)
                }
            offered |= names
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            offered.add(node.name)
    return {name for name in offered if not name.startswith("_")}


def imported_names(path: str) -> set[tuple[str, str]]:
    """Each (module, name) a Python file imports with `from module import name`, relative imports resolved."""
    tree = ast.parse((ROOT / path).read_text(), filename=path)
    package = Path(path).with_suffix("").parts
    package = package[1:-1] if package[0] == "src" else package[:-1]
    found: set[tuple[str, str]] = set()
    modules: dict[
        str, str
    ] = {}  # each name bound to a module, so `timeline.SPACING_SECONDS` reaches timeline's interface
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else ()
            module = ".".join([*base, *([node.module] if node.module else [])])
            found |= {(module, alias.name) for alias in node.names}
            modules |= {alias.asname or alias.name: f"{module}.{alias.name}" for alias in node.names}
        elif isinstance(node, ast.Import):
            modules |= {alias.asname: alias.name for alias in node.names if alias.asname}
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in modules:
            found.add((modules[node.value.id], node.attr))
    return found


def interface_breaches(files: list[str]) -> list[str]:
    """Each name a folder's `__init__.py` offers that no file outside the folder imports from it, and each name a file
    outside the folder imports from it that it doesn't offer."""
    python_files = [path for path in files if path.endswith(".py")]
    imports = {path: imported_names(path) for path in python_files}
    breaches = []
    for init in sorted(path for path in python_files if path.startswith("src/") and path.endswith("/__init__.py")):
        folder = init.removesuffix("__init__.py")
        module = ".".join(Path(folder).parts[1:])
        offered = offered_names(ROOT / init)
        used = {
            (path, name)
            for path, found in imports.items()
            if not path.startswith(folder)
            for imported, name in found
            if imported == module and not name.startswith("__") and not is_module(f"{module}.{name}")
        }
        unused = offered - {name for _, name in used}
        breaches += [
            f"{init} offers {name}, which nothing outside {folder} imports"
            for name in sorted(unused)
            if not is_module(f"{module}.{name}")
        ]
        breaches += [
            f"{path} imports {name} from {module}, which its {init} doesn't offer"
            for path, name in sorted(used)
            if name not in offered
        ]
    return breaches


def private_names_imported(files: list[str]) -> list[str]:
    """Each private name of a Voicewell module that a file imports. Ruff sees one reached by a dot, but not one imported."""
    return [
        f"{path} imports {name}, which {module} keeps to itself"
        for path in files
        if path.endswith(".py")
        for module, name in sorted(imported_names(path))
        if module.startswith("voicewell") and name.startswith("_") and not name.startswith("__")
    ]


def files_among_the_commands(files: list[str]) -> list[str]:
    """Each file directly in scripts/ that no one runs by name: one with an ending, or that can't be run. What Claude
    Code's own settings run by its path stays, as a session already open would look for it there."""
    run_by_claude_code = (ROOT / ".claude/settings.json").read_text()
    return [
        f"{path} sits among the commands people and agents run by name, but isn't one: a command has no ending and can be run"
        for path in files
        if Path(path).parent == Path("scripts")
        and path not in run_by_claude_code
        and (Path(path).suffix or not os.access(ROOT / path, os.X_OK))
    ]


def check_shape() -> int:
    files = kept_files()
    breaches = [
        f"{path} is a test, or kept for tests, but isn't named as a test: a program's tests sit in one file beside it, "
        "named test_<program>.py or <program>.test.ts, and anything else kept for tests is a program of its own"
        for path in files
        if looks_like_a_test(path) and not SEAM_TEST.search(path)
    ]
    for breach in breaches:
        print(breach)
    others = [*interface_breaches(files), *private_names_imported(files), *files_among_the_commands(files)]
    for breach in others:
        print(breach)
    return 1 if breaches or others else 0


if __name__ == "__main__":
    sys.exit(check_shape())
