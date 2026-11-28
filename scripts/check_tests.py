"""Holds the tests to their shape and size (ADR 39; CODING_STANDARDS.md, Tests). Run by scripts/check.

`shape` fails when a test, or anything kept for tests such as a fake or fixture, sits anywhere but the three
seam files or the Phone page's journey-test folder, or when a seam test imports past its seam's interface.
`suite` runs the whole suite, fails when a test fails or the suite takes more than two minutes, and on success
prints every test's name grouped by the program it enters and its feature (a test class).
Each prints what is wrong and exits 1 on a breach; neither changes any file.
"""

import ast
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The two-minute budget is the decision, not a tuning (ADR 39).
BUDGET_SECONDS = 120


@dataclass(frozen=True)
class PythonSeam:
    title: str
    # What a test of this seam may import from voicewell: the program's startup, and the interfaces of the
    # modules that offer the fakes and definitions it enters with (ADR 39, 42). Nothing deeper.
    interface: frozenset[str]


PYTHON_SEAMS = {
    "tests/test_front_desk.py": PythonSeam(
        "The Front desk",
        frozenset({"voicewell.startups.front_desk", "voicewell.renting", "voicewell.clock"}),
    ),
    "tests/test_session.py": PythonSeam(
        "A session",
        frozenset({"voicewell.startups.session_gpu", "voicewell.renting", "voicewell.clock", "voicewell.phone_link"}),
    ),
}
PHONE_PAGE_SEAM = "tests/phone_page.test.ts"
# The Phone page's seam test reaches the page only through its pure piece, imported by this path,
# and imports nothing else but its test library.
PHONE_PAGE_INTERFACE = "phone_page/src/pure_piece"
PHONE_PAGE_LIBRARIES = {"vitest"}
JOURNEY_FOLDER = "tests/phone_page_journeys/"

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
    return path in PYTHON_SEAMS or path == PHONE_PAGE_SEAM or path.startswith(JOURNEY_FOLDER)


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
    return path.with_suffix(".py").is_file() or path.is_dir()


def python_seam_breaches(path: str, seam: PythonSeam) -> list[str]:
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


def phone_page_seam_breaches() -> list[str]:
    breaches = []
    text = (ROOT / PHONE_PAGE_SEAM).read_text()
    for match in SCRIPT_IMPORT.finditer(text):
        target = match.group(1)
        if target in PHONE_PAGE_LIBRARIES:
            continue
        reached = (ROOT / PHONE_PAGE_SEAM).parent.joinpath(target).resolve()
        if re.sub(r"\.[cm]?[jt]sx?$", "", reached.as_posix()) != (ROOT / PHONE_PAGE_INTERFACE).as_posix():
            line = text.count("\n", 0, match.start()) + 1
            breaches.append(
                f"{PHONE_PAGE_SEAM}:{line} imports {target}, past its seam; "
                f"the Phone page's test imports only {PHONE_PAGE_INTERFACE}"
            )
    return breaches


def check_shape() -> int:
    files = project_files()
    breaches = [
        f"{path} is a test, or kept for tests, outside the three seam files and {JOURNEY_FOLDER}"
        for path in files
        if not is_allowed_place(path) and looks_like_a_test(path)
    ]
    for path, seam in PYTHON_SEAMS.items():
        if path in files:
            breaches += python_seam_breaches(path, seam)
    if PHONE_PAGE_SEAM in files:
        breaches += phone_page_seam_breaches()
    for breach in breaches:
        print(breach)
    if breaches:
        print("Tests live only in the seam files and reach a program only through its seam (CODING_STANDARDS.md).")
    return 1 if breaches else 0


def check_suite() -> int:
    seams = [path for path in PYTHON_SEAMS if (ROOT / path).is_file()]
    if not seams:
        print_test_names([])
        return 0
    with tempfile.TemporaryDirectory() as scratch:
        report = Path(scratch) / "report.xml"
        try:
            run = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", f"--junitxml={report}", *seams],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=BUDGET_SECONDS,
            )
        except subprocess.TimeoutExpired:
            print(
                f"The suite took more than {BUDGET_SECONDS // 60} minutes. Prune it; the budget is never raised (ADR 39)."
            )
            return 1
        # pytest's exit code 5 means a seam file holds no tests yet.
        if run.returncode not in (0, 5):
            print(run.stdout + run.stderr)
            return 1
        print_test_names(list(ElementTree.parse(report).getroot().iter("testcase")))
    return 0


def print_test_names(cases: list[ElementTree.Element]) -> None:
    """One line per test, its name read as a sentence, under its program and its feature (its class)."""
    by_seam: dict[str, dict[str, list[str]]] = {}
    for case in cases:
        # pytest names a test's place "tests.test_front_desk.TestRefunds": its folder, file and class.
        folder, file, *test_class = case.get("classname", "").split(".")
        seam = PYTHON_SEAMS[f"{folder}/{file}.py"]
        sentence = case.get("name", "").removeprefix("test_").replace("_", " ")
        by_seam.setdefault(seam.title, {}).setdefault("".join(test_class), []).append(sentence)
    count = sum(len(names) for features in by_seam.values() for names in features.values())
    print(f"What the product promises: {count} tests")
    for title, features in by_seam.items():
        print(f"\n{title}")
        for feature, names in features.items():
            indent = "  "
            if feature:
                print(f"  {readable_feature(feature)}")
                indent = "    "
            for name in names:
                print(f"{indent}- {name}")


def readable_feature(test_class: str) -> str:
    """`TestStartingASession` reads as "Starting a session", and `TestGPURental` as "GPU rental"."""
    words = re.findall(r"[A-Z]+(?![a-z])|[A-Z][a-z0-9]*", test_class.removeprefix("Test"))
    later = [word if word.isupper() and len(word) > 1 else word.lower() for word in words[1:]]
    return " ".join(words[:1] + later) if words else test_class


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["shape"]:
            sys.exit(check_shape())
        case ["suite"]:
            sys.exit(check_suite())
        case _:
            sys.exit("Usage: check_tests.py shape|suite")
