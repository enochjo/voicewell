"""The shape check: tests live only at their seams and enter only through them (ADR 150;
CODING_STANDARDS.md, Tests), and each folder's interface offers only what is used from outside it (ADR 102;
CODING_STANDARDS.md, Modules are deep).
Run by scripts/check, as `python scripts/shape.py`.

`check_shape` fails when a test, or anything kept for tests such as a fake or fixture, sits anywhere but the seam files,
when a seam test imports past its seam's interface, when a seam's file is missing, when vitest.config.ts, which
can't read pyproject.toml's table of seams, disagrees with it, or when a folder's `__init__.py` offers a name that no
file outside the folder, in source, tests or scripts, imports from it, or a file outside imports one it doesn't offer.
It prints what is wrong and exits 1 on a breach.
"""

import ast
import re
import subprocess
import sys
from pathlib import Path

from project_settings import ROOT, SEAMS, VITEST_SEAMS, Seam

TEST_FOLDERS = {"tests", "test", "__tests__"}
TEST_FILE_NAME = re.compile(r"^(test_.*\.py|.*_test\.py|conftest\.py|.*\.(test|spec)\.[cm]?[jt]sx?)$")
SCRIPT_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs"}
TEST_LIBRARY_IMPORT = re.compile(r"""(from|import|require\()\s*['"](vitest|@playwright/test)['"]""")
SCRIPT_IMPORT = re.compile(r"""(?:from|import|import\(|require\()\s*['"]([^'"]+)['"]""")


def project_files() -> list[str]:
    """Every file in the repository that git would keep: committed, staged or new, but not ignored."""
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [path for path in listed.splitlines() if (ROOT / path).is_file()]


def is_allowed_place(path: str) -> bool:
    return any(path == seam.path for seam in SEAMS)


def looks_like_a_test(path: str) -> bool:
    """A test file by its name or folder, or a file that uses a test library."""
    file = Path(path)
    if TEST_FILE_NAME.match(file.name) or TEST_FOLDERS.intersection(file.parts[:-1]):
        return True
    if file.suffix == ".py":
        # pytest runs only the seam files, so a test function elsewhere never runs; using pytest is what shows one.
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
    # Named exactly, since the Mac's disk would also find scenarios.py for SCENARIOS.
    return path.parent.is_dir() and bool({path.name, f"{path.name}.py"} & {one.name for one in path.parent.iterdir()})


def python_seam_breaches(seam: Seam) -> list[str]:
    path = seam.path
    tree = ast.parse((ROOT / path).read_text(), filename=path)
    breaches = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        reached = ["(a relative import)"] if isinstance(node, ast.ImportFrom) and node.level else imported_modules(node)
        for module in reached:
            if module.split(".")[0] in ("voicewell", "(a relative import)") and module not in seam.interface:
                breaches.append(
                    f"{path}:{node.lineno} imports {module}, past its seam; "
                    f"its seam test imports only {', '.join(sorted(seam.interface))}"
                )
    return breaches


def page_seam_breaches(seam: Seam) -> list[str]:
    breaches = []
    text = (ROOT / seam.path).read_text()
    allowed = {(ROOT / interface).as_posix() for interface in seam.interface}
    for match in SCRIPT_IMPORT.finditer(text):
        target = match.group(1)
        if target in seam.libraries:
            continue
        reached = (ROOT / seam.path).parent.joinpath(target).resolve()
        if re.sub(r"\.[cm]?[jt]sx?$", "", reached.as_posix()) not in allowed:
            line = text.count("\n", 0, match.start()) + 1
            breaches.append(
                f"{seam.path}:{line} imports {target}, past its seam; "
                f"{seam.title}'s test imports only {', '.join(sorted(seam.interface))}"
            )
    return breaches


def test_runner_config_breaches() -> list[str]:
    """Where vitest.config.ts, which can't read pyproject.toml, disagrees with it."""
    breaches = []
    vitest = (ROOT / "vitest.config.ts").read_text()
    include = re.search(r"\binclude:\s*\[([^\]]*)\]", vitest)
    included = re.findall(r"""['"]([^'"]+)['"]""", include.group(1)) if include else []
    if included != list(VITEST_SEAMS):
        breaches.append(
            f"vitest.config.ts includes {', '.join(included) or 'nothing'}, but pyproject.toml's seams Vitest runs "
            f"are {', '.join(VITEST_SEAMS)}"
        )
    return breaches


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
        breaches += [
            f"{init} offers {name}, which nothing outside {folder} imports"
            for name in sorted(offered - {name for _, name in used})
            if not is_module(f"{module}.{name}")
        ]
        breaches += [
            f"{path} imports {name} from {module}, which its {init} doesn't offer"
            for path, name in sorted(used)
            if name not in offered
        ]
    return breaches


def check_shape() -> int:
    files = project_files()
    breaches = [
        f"{path} is a test, or kept for tests, outside pyproject.toml's seam files"
        for path in files
        if not is_allowed_place(path) and looks_like_a_test(path)
    ]
    for seam in SEAMS:
        if seam.path not in files:
            breaches.append(f"{seam.path}, {seam.title}'s seam test file in pyproject.toml, is missing")
        elif seam.is_python:
            breaches += python_seam_breaches(seam)
        else:
            breaches += page_seam_breaches(seam)
    breaches += test_runner_config_breaches()
    for breach in breaches:
        print(breach)
    if breaches:
        print(
            "Tests live only in the seam files pyproject.toml lists, and reach a program only through its seam "
            "(CODING_STANDARDS.md)."
        )
    interface = interface_breaches(files)
    for breach in interface:
        print(breach)
    if interface:
        print(
            "Modules are deep: an interface offers only what is used from outside its module; make the rest private, "
            "and reach a folder only through what its interface offers (CODING_STANDARDS.md)."
        )
    return 1 if breaches or interface else 0


if __name__ == "__main__":
    sys.exit(check_shape())
