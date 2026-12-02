"""The shape check: tests live only at their seams and enter only through them (ADRs 39, 70; CODING_STANDARDS.md, Tests).

`check_shape` fails when a test, or anything kept for tests such as a fake or fixture, sits anywhere but the seam files
or the Phone page's journey-test folder, when a seam test imports past its seam's interface, when a seam's file or the
journey-test folder is missing, or when vitest.config.ts or playwright.config.ts, which can't read pyproject.toml's
table of seams, disagree with it. It also fails when .dockerignore lets into the Front desk's image a module that only
the session tests and the Bench play Phones with, which pyproject.toml's contract keeps every deployed program from
loading.
"""

import ast
import re
import subprocess
import tomllib
from pathlib import Path

from seams import JOURNEYS, PHONE_PAGE_SEAM, ROOT, SEAMS, Seam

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
    return any(path == seam.path for seam in SEAMS) or path.startswith(f"{JOURNEYS.folder}/")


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


def phone_page_seam_breaches(seam: Seam) -> list[str]:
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
    """Where vitest.config.ts or playwright.config.ts, which can't read pyproject.toml, disagree with it."""
    breaches = []
    vitest = (ROOT / "vitest.config.ts").read_text()
    include = re.search(r"\binclude:\s*\[([^\]]*)\]", vitest)
    included = re.findall(r"""['"]([^'"]+)['"]""", include.group(1)) if include else []
    if included != [PHONE_PAGE_SEAM.path]:
        breaches.append(
            f"vitest.config.ts includes {', '.join(included) or 'nothing'}, but pyproject.toml's seam for "
            f"{PHONE_PAGE_SEAM.title} is {PHONE_PAGE_SEAM.path}"
        )
    playwright = (ROOT / "playwright.config.ts").read_text()
    for option, expected in (("testDir", JOURNEYS.folder), ("outputDir", JOURNEYS.screenshots)):
        found = re.search(rf"""\b{option}:\s*['"]([^'"]*)['"]""", playwright)
        if found is None or found.group(1) != expected:
            breaches.append(
                f"playwright.config.ts's {option} is {found.group(1) if found else 'not set'}, but pyproject.toml's "
                f"[tool.voicewell.journeys] says {expected}"
            )
    return breaches


# The contract listing the modules only the session tests and the Bench play Phones with (pyproject.toml).
KEPT_OUT_OF_THE_IMAGE = "No deployed program loads the Stand-in Phone or Playing a table"


def deployed_image_breaches() -> list[str]:
    """Each module the KEPT_OUT_OF_THE_IMAGE contract names whose file .dockerignore doesn't leave out of the image."""
    contracts = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["importlinter"]["contracts"]
    kept_out = next(contract for contract in contracts if contract["name"] == KEPT_OUT_OF_THE_IMAGE)
    ignored = set((ROOT / ".dockerignore").read_text().splitlines())
    files = (f"src/{module.replace('.', '/')}.py" for module in kept_out["forbidden_modules"])
    return [
        f"{file} would be in the Front desk's image: .dockerignore must leave it out, as only tests and the Bench load it"
        for file in files
        if file not in ignored
    ]


def check_shape() -> int:
    files = project_files()
    breaches = [
        f"{path} is a test, or kept for tests, outside pyproject.toml's seam files and {JOURNEYS.folder}/"
        for path in files
        if not is_allowed_place(path) and looks_like_a_test(path)
    ]
    for seam in SEAMS:
        if seam.path not in files:
            breaches.append(f"{seam.path}, {seam.title}'s seam test file in pyproject.toml, is missing")
        elif seam.is_python:
            breaches += python_seam_breaches(seam)
        else:
            breaches += phone_page_seam_breaches(seam)
    if not any(path.startswith(f"{JOURNEYS.folder}/") for path in files):
        breaches.append(f"{JOURNEYS.folder}/, the folder of {JOURNEYS.title} in pyproject.toml, is missing")
    breaches += test_runner_config_breaches()
    breaches += deployed_image_breaches()
    for breach in breaches:
        print(breach)
    if breaches:
        print(
            "Tests live only in the seam files pyproject.toml lists, and reach a program only through its seam "
            "(CODING_STANDARDS.md)."
        )
    return 1 if breaches else 0
