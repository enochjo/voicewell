"""The Module map (scripts/module-map): one self-contained web page picturing the code base, for the owner's eyes only.

It measures today's code, the checked-out commit's, and every merge to main before it, main's first-parent commits back
to the first, each straight from git without checking anything out, so the page can show how the code changed since any
of them. It writes the page to a temporary place, printing its path; it keeps nothing in the repository, saves nothing
between runs and reads no network. The same commit, with the same saved test timings, always gives the same page. Each
module's description, and how the tests at each place they enter get in, comes from the hand-written list beside it,
scripts/module_map.toml.

What it measures, per module (a top-level package of src/voicewell, or the Phone page's phone_page/src):
- lines of code, the non-blank lines that aren't comments, and lines of comments, Python's docstrings included, leaving
  out third-party code copied into a module (the folders pyproject.toml's ruff settings exclude);
- how many things it offers to others, the names its package's `__all__` lists, or the Phone page's exports;
- which modules it uses, from the imports between top-level packages, the relation the "layers" check enforces, and
  the layers themselves, read from that check's configuration.

And where tests plug in: each seam file the shape check (scripts/check_tests.py) names, and its journey tests' folder,
with its number of tests, the modules its tests import and the fakes among the names they import. The journeys import
nothing of the programs, so they are read through the program they drive.

And how long each place's tests took in the last passing check run, against their Slow line, read from the file the checks
keep them in (scripts/check_tests.py, which reads them for it); the map never runs the tests itself.

And, last, its outside systems, found from ADR 39's layout: each port's package, the folder holding its adapter, fake or Replay
(a module, or a package, named `adapter`, `fake` or `replay`), owned by the module the folder sits in.
"""

import ast
import io
import json
import posixpath
import re
import subprocess
import sys
import tempfile
import tokenize
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal, Self

# The checks keep the test timings, and know how they are saved; the map only reads them.
from check_tests import saved_timings

ROOT = Path(__file__).resolve().parent.parent
CATALOGUE = ROOT / "scripts/module_map.toml"
PAGE_TEMPLATE = ROOT / "scripts/module_map.html"
PAGE = Path(tempfile.gettempdir()) / "voicewell-module-map.html"

PACKAGES = "src/voicewell/"
PHONE_PAGE = "phone_page"
PHONE_PAGE_SOURCE = "phone_page/src/"
COUNTED = (".py", ".ts", ".tsx")
# How `git log` writes a commit for the map: its id, short id, date and subject, apart by NULs.
COMMIT_FORMAT = "%H%x00%h%x00%cs%x00%s"
# A file the Phone page keeps generated from a Python module, as its copy of the Phone link (ADR 40), says so first.
GENERATED_FROM = re.compile(r"\A// Generated from voicewell\.(\w+)")
# The kinds of export the Phone page has ever had.
TS_EXPORT = re.compile(r"^export\s+(?:function|const|type|interface)\s+\w+", re.MULTILINE)

# Where tests plug in: the shape check names the seam files and the journey tests' folder (ADRs 39, 70).
SHAPE_CHECK = "scripts/check_tests.py"
TESTS = "tests"
# The program the journey tests drive, through playwright.config.ts and scripts/run-on-the-mac; they import none of it.
JOURNEYS_DRIVE = f"{PACKAGES}startups/on_the_mac.py"
# A Vitest or Playwright test, `test(...)`, `it(...)` or a variant such as `test.skip(...)`, but not a `test.step`.
TS_TEST = re.compile(r"^\s*(?:test|it)(?:\.(?!step\b)\w+)?\(", re.MULTILINE)
TS_IMPORT = re.compile(r"""(?:from|import)\s*['"]([^'"]+)['"]""")


class Git:
    """Reads commits' files straight from the repository's history, through one long-lived `git cat-file`."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.batch = subprocess.Popen(
            ["git", "-C", str(root), "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        assert self.batch.stdin is not None
        self.batch.stdin.close()
        self.batch.wait()

    def run(self, *args: str) -> str:
        """What a git command prints."""
        return subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, check=True).stdout

    def files(self, commit: str, *paths: str) -> dict[str, str]:
        """Every file under `paths` at `commit`, path to blob id."""
        listing = self.run("ls-tree", "-r", "-z", commit, "--", *paths)
        files = {}
        for row in filter(None, listing.split("\0")):
            meta, path = row.split("\t", 1)
            files[path] = meta.split()[2]
        return files

    def text(self, blob: str) -> str:
        """A file's text, by its blob id."""
        assert self.batch.stdin is not None and self.batch.stdout is not None
        self.batch.stdin.write(blob.encode() + b"\n")
        self.batch.stdin.flush()
        size = int(self.batch.stdout.readline().split()[2])
        body = self.batch.stdout.read(size)
        self.batch.stdout.read(1)
        return body.decode()


@dataclass(frozen=True)
class LineCounts:
    """How many non-blank lines there are: those of code, and those of comments, Python's docstrings included."""

    code: int = 0
    comments: int = 0

    def __add__(self, other: "LineCounts") -> "LineCounts":
        return LineCounts(self.code + other.code, self.comments + other.comments)


def python_lines(source: str) -> LineCounts:
    """Comment lines are those holding only a comment, or part of a docstring; code lines are every other non-blank."""
    comment_only: set[int] = set()
    with_code: set[int] = set()
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            comment_only.add(token.start[0])
        elif token.type not in (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER):
            with_code.update(range(token.start[0], token.end[0] + 1))
    docstrings: set[int] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) and node.body:
            first = node.body[0]
            if (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
            ):
                docstrings.update(range(first.lineno, (first.end_lineno or first.lineno) + 1))
    code = comments = 0
    for number, line in enumerate(source.splitlines(), 1):
        if not line.strip():
            continue
        if number in docstrings or (number in comment_only and number not in with_code):
            comments += 1
        else:
            code += 1
    return LineCounts(code, comments)


def typescript_lines(source: str) -> LineCounts:
    """Comment lines are those starting `//`, or inside a `/* */` comment; code lines are every other non-blank."""
    code = comments = 0
    in_block = False
    for line in source.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if in_block:
            comments += 1
            in_block = "*/" not in stripped
        elif stripped.startswith("//"):
            comments += 1
        elif stripped.startswith("/*"):
            comments += 1
            in_block = "*/" not in stripped
        else:
            code += 1
    return LineCounts(code, comments)


def python_uses(path: str, source: str) -> set[str]:
    """The top-level packages of voicewell a Python file imports, relative imports resolved."""
    parts = path.removeprefix("src/").removesuffix(".py").split("/")
    package = parts[:-1]
    used: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name.split(".") for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            module = base + (node.module.split(".") if node.module else [])
            # `from voicewell import hearing` imports the package itself.
            names = [module + [alias.name] for alias in node.names] if module == ["voicewell"] else [module]
        else:
            continue
        used.update(name[1] for name in names if len(name) > 1 and name[0] == "voicewell")
    return used


def python_offers(source: str) -> int | None:
    """The number of names `__all__` lists; None without one, as the startups' package has."""
    for node in ast.parse(source).body:
        match node:
            case ast.Assign(targets=[ast.Name(id="__all__")], value=ast.List(elts=names) | ast.Tuple(elts=names)):
                return len(names)
            case _:
                pass
    return None


def typescript_offers(source: str) -> int:
    """The number of names a TypeScript file exports."""
    return len(TS_EXPORT.findall(source))


@dataclass(frozen=True)
class Layer:
    """One of the "layers" check's layers, top first. Its modules may use those of every layer below; `independent`
    ones (written `a | b`) may not use each other, the others (`a : b`) may."""

    modules: list[str]
    independent: bool


def layers(pyproject: dict[str, Any]) -> list[Layer]:
    """The "layers" check's layers, read from its import-linter contract; none before the check existed."""
    for contract in pyproject.get("tool", {}).get("importlinter", {}).get("contracts", []):
        if contract.get("type") == "layers" and "voicewell" in contract.get("containers", []):
            return [
                Layer([name.strip(" ()") for name in re.split(r"[|:]", layer)], "|" in layer)
                for layer in contract["layers"]
            ]
    return []


def copied_folders(pyproject: dict[str, Any]) -> list[str]:
    """Third-party code copied unchanged into a module is held to its makers' standards, so ruff leaves it out."""
    excluded = pyproject.get("tool", {}).get("ruff", {}).get("extend-exclude", [])
    return [folder.rstrip("/") + "/" for folder in excluded]


@dataclass
class LeftOut:
    """Third-party code copied into a module, in `folder`, left out of the module's lines."""

    folder: str
    lines: LineCounts


@dataclass(frozen=True)
class FileMeasure:
    """One file's part of its module's numbers. `offers` is set only for a package's `__init__.py` and the Phone page's
    files; `generated_from` names the module a generated file is the Phone page's copy of."""

    lines: LineCounts
    uses: frozenset[str] = frozenset()
    offers: int | None = None
    generated_from: str | None = None


def measure_file(path: str, module: str, source: str) -> FileMeasure:
    """Measures one file of `module`."""
    if path.endswith(".py"):
        offers = python_offers(source) if path == f"{PACKAGES}{module}/__init__.py" else None
        return FileMeasure(python_lines(source), frozenset(python_uses(path, source) - {module}), offers)
    lines = typescript_lines(source)
    if generated := GENERATED_FROM.match(source):
        return FileMeasure(lines, generated_from=generated[1])
    return FileMeasure(lines, offers=typescript_offers(source))


@dataclass
class Module:
    """A module's code, measured. `offers` is None when its package names nothing it offers, as the startups'."""

    lines: LineCounts = field(default_factory=LineCounts)
    offers: int | None = None
    uses: set[str] = field(default_factory=set)
    left_out: list[LeftOut] = field(default_factory=list)


@dataclass(frozen=True)
class Commit:
    sha: str
    short: str
    date: str
    subject: str


@dataclass(frozen=True)
class WrongWay:
    """A module using one the layers put `above` it, or `beside` it among siblings that may not use each other."""

    user: str
    used: str
    where: Literal["above", "beside"]


@dataclass(frozen=True)
class TestPlace:
    """Where one kind of test enters: a seam, by the file the shape check names, or the Phone page's journey tests, the
    one other kind, by their folder; either is its `key`.
    `title` is the shape check's name for it, None where the check names none. `reaches` are the modules its tests
    import, and `fakes` the fakes among the names they import."""

    key: str
    title: str | None
    tests: int
    reaches: list[str]
    fakes: list[str]


# What may sit beside an outside system's port (ADR 39), each as a module or a package of that name.
BESIDE_A_PORT = ("adapter", "fake", "replay")


@dataclass(frozen=True)
class Port:
    """An outside system's port: its package, under src/voicewell, the module holding it, and which of its adapter (the
    real connection), its fake (the stand-in for tests) and its Replay (for the Bench) sit beside it."""

    package: str
    module: str
    adapter: bool
    fake: bool
    replay: bool


def ports(paths: list[str]) -> list[Port]:
    """Every port among a commit's files, by its package; a package holding none of the three isn't a port."""
    beside: dict[str, set[str]] = {}
    for path in paths:
        if not path.startswith(PACKAGES):
            continue
        parts = path.removeprefix(PACKAGES).removesuffix(".py").split("/")
        for depth, part in enumerate(parts[1:], 1):
            if part in BESIDE_A_PORT:
                beside.setdefault("/".join(parts[:depth]), set()).add(part)
                break
    return [
        Port(package, package.split("/")[0], "adapter" in held, "fake" in held, "replay" in held)
        for package, held in sorted(beside.items())
    ]


@dataclass
class Snapshot:
    """A commit's code, measured."""

    commit: Commit
    layers: list[Layer]
    modules: dict[str, Module]
    # Where tests enter; none before the shape check.
    test_places: list[TestPlace]
    ports: list[Port]

    def as_data(self) -> dict[str, Any]:
        """Everything the page draws of this commit, as JSON-ready data in a fixed order."""
        data = asdict(self)
        for module in data["modules"].values():
            module["uses"] = sorted(module["uses"])
        data["wrong_way"] = [asdict(wrong) for wrong in self.wrong_way()]
        return data

    def wrong_way(self) -> list[WrongWay]:
        """Each use that crosses the layers the wrong way. A package the layers don't name yet crosses nothing."""
        place = {name: (index, layer.independent) for index, layer in enumerate(self.layers) for name in layer.modules}
        wrong = []
        for user, module in sorted(self.modules.items()):
            for used in sorted(module.uses):
                if user in place and used in place:
                    (user_layer, independent), (used_layer, _) = place[user], place[used]
                    if used_layer < user_layer:
                        wrong.append(WrongWay(user, used, "above"))
                    elif used_layer == user_layer and independent:
                        wrong.append(WrongWay(user, used, "beside"))
        return wrong


def module_of(path: str) -> str | None:
    """The module a file belongs to: its top-level package, or the Phone page; None for any other file."""
    if path.startswith(PHONE_PAGE_SOURCE):
        return PHONE_PAGE
    parts = path.removeprefix(PACKAGES).split("/")
    return parts[0] if path.startswith(PACKAGES) and len(parts) > 1 else None


def history(git: Git) -> list[Commit]:
    """Today's commit, the checked-out one, then every merge to main before it, newest first, back to main's first
    commit. The merges are main's first-parent commits from where today's commit meets main; checked out on main, today
    is main's newest merge itself."""
    today = git.run("rev-parse", "HEAD").strip()
    since = git.run("merge-base", "HEAD", "main").strip()
    commits = [commit(row) for row in git.run("log", "--first-parent", f"--format={COMMIT_FORMAT}", since).splitlines()]
    if since != today:
        commits.insert(0, commit(git.run("log", "-1", f"--format={COMMIT_FORMAT}", today).rstrip("\n")))
    return commits


def commit(row: str) -> Commit:
    """A commit, from a row of `git log` in COMMIT_FORMAT."""
    sha, short, date, subject = row.split("\0")
    return Commit(sha, short, date, subject)


@dataclass(frozen=True)
class ShapeCheckPlaces:
    """What the shape check names, at one commit: each seam file and the journey tests' folder, with its title, None
    where it names none."""

    seam_files: dict[str, str | None]
    journey_folder: str | None
    journeys_title: str | None


def shape_check_places(source: str) -> ShapeCheckPlaces:
    """Reads the shape check's constants from its source, by their names there, as an earlier commit's can't be run."""
    seam_files: dict[str, str | None] = {}
    constants: dict[str, object] = {}
    for node in ast.parse(source).body:
        match node:
            case ast.Assign(targets=[ast.Name(id="PYTHON_SEAMS")], value=ast.Dict(keys=keys, values=values)):
                for key, value in zip(keys, values, strict=True):
                    if isinstance(key, ast.Constant) and isinstance(key.value, str):
                        title = value.args[0] if isinstance(value, ast.Call) and value.args else None
                        seam_files[key.value] = (
                            title.value if isinstance(title, ast.Constant) and isinstance(title.value, str) else None
                        )
            case ast.Assign(targets=[ast.Name(id=name)], value=ast.Constant(value=value)):
                constants[name] = value
            case _:
                pass

    def text(name: str) -> str | None:
        value = constants.get(name)
        return value if isinstance(value, str) else None

    if (phone_page_seam := text("PHONE_PAGE_SEAM")) is not None:
        seam_files[phone_page_seam] = text("PHONE_PAGE_TITLE")
    return ShapeCheckPlaces(seam_files, text("JOURNEY_FOLDER"), text("JOURNEYS_TITLE"))


def pytest_functions(source: str) -> int:
    """The test functions in a pytest file: `test_` functions at its top or in its `Test` classes. A parametrized one
    counts once, as the spec's counts do, though the check's run counts each of its cases."""
    count = 0
    for node in ast.parse(source).body:
        bodies = [node] if not isinstance(node, ast.ClassDef) else node.body if node.name.startswith("Test") else []
        count += sum(
            isinstance(inner, ast.FunctionDef | ast.AsyncFunctionDef) and inner.name.startswith("test_")
            for inner in bodies
        )
    return count


def typescript_tests(source: str) -> int:
    """The tests in a Vitest or Playwright file."""
    return len(TS_TEST.findall(source))


def typescript_uses(path: str, source: str) -> set[str]:
    """The modules a TypeScript file imports by a relative path, as the Phone page's seam test imports its pure piece."""
    folder = path.rsplit("/", 1)[0]
    used = set()
    for imported in TS_IMPORT.findall(source):
        if imported.startswith("."):
            module = module_of(f"{posixpath.normpath(posixpath.join(folder, imported))}.ts")
            if module is not None:
                used.add(module)
    return used


def python_file(module: str, files: dict[str, str]) -> str | None:
    """Where a dotted voicewell module's source is at a commit, if it is there."""
    base = "src/" + module.replace(".", "/")
    return next((path for path in (f"{base}.py", f"{base}/__init__.py") if path in files), None)


def stands_in(node: ast.ClassDef) -> bool:
    """Whether a class of a port's `fake.py` is the fake itself, not a record or error it comes with, as the Listener's
    fake has its `Said` lines, a dataclass, and RunPod's its `NeverEnds`, an exception."""
    decorators = [decorator.func if isinstance(decorator, ast.Call) else decorator for decorator in node.decorator_list]
    records = [decorator for decorator in decorators if isinstance(decorator, ast.Name) and decorator.id == "dataclass"]
    errors = [base for base in node.bases if isinstance(base, ast.Name) and base.id.endswith(("Exception", "Error"))]
    return not records and not errors


class Measurer:
    """Measures commits' code read from git without checking them out. Each file is measured once a run, however many
    commits hold it unchanged, so measuring every merge takes seconds; nothing is kept once the run ends."""

    def __init__(self, git: Git) -> None:
        self.git = git
        self.measured: dict[tuple[str, str], FileMeasure] = {}
        self.trees: dict[str, ast.Module] = {}

    def tree(self, blob: str) -> ast.Module:
        """A Python file's syntax tree, by its blob id, read once a run as the files' fakes are looked up."""
        if blob not in self.trees:
            self.trees[blob] = ast.parse(self.git.text(blob))
        return self.trees[blob]

    def file(self, path: str, module: str, blob: str) -> FileMeasure:
        """A file's measure, by its path and blob id; the path counts too, as relative imports are read from it."""
        key = (path, blob)
        if key not in self.measured:
            self.measured[key] = measure_file(path, module, self.git.text(blob))
        return self.measured[key]

    def snapshot(self, commit: Commit) -> Snapshot:
        """Every module's code at a commit, measured."""
        files = self.git.files(commit.sha, PACKAGES, PHONE_PAGE_SOURCE, "pyproject.toml")
        # The first commits, before any code, had no pyproject.toml.
        pyproject = tomllib.loads(self.git.text(files["pyproject.toml"])) if "pyproject.toml" in files else {}
        copied = copied_folders(pyproject)
        modules: dict[str, Module] = {}
        for path, blob in sorted(files.items()):
            name = module_of(path)
            if name is None or not path.endswith(COUNTED):
                continue
            module = modules.setdefault(name, Module())
            part = self.file(path, name, blob)
            folder = next((folder for folder in copied if path.startswith(folder)), None)
            if folder is not None:
                left_out = next((left for left in module.left_out if left.folder == folder), None)
                if left_out is None:
                    module.left_out.append(left_out := LeftOut(folder, LineCounts()))
                left_out.lines += part.lines
                continue
            module.lines += part.lines
            module.uses |= part.uses
            if part.generated_from is not None:
                module.uses.add(part.generated_from)
            if part.offers is not None:
                module.offers = (module.offers or 0) + part.offers
        return Snapshot(
            commit, layers(pyproject), modules, self.test_places(commit, files, modules), ports(sorted(files))
        )

    def test_places(self, commit: Commit, code: dict[str, str], modules: dict[str, Module]) -> list[TestPlace]:
        """Where tests plug in at a commit, read from the seam files and journey folder the shape check names there. A
        seam the check names before its file exists has no tests yet."""
        files = self.git.files(commit.sha, TESTS, SHAPE_CHECK) | code
        if SHAPE_CHECK not in files:
            return []
        places = shape_check_places(self.git.text(files[SHAPE_CHECK]))
        test_places = []
        for path, title in places.seam_files.items():
            if path not in files:
                test_places.append(TestPlace(path, title, 0, [], []))
            elif path.endswith(".py"):
                source = self.git.text(files[path])
                reaches = python_uses(path, source)
                fakes = self.fakes_imported(path, files)
                test_places.append(TestPlace(path, title, pytest_functions(source), sorted(reaches), sorted(fakes)))
            else:
                source = self.git.text(files[path])
                test_places.append(
                    TestPlace(path, title, typescript_tests(source), sorted(typescript_uses(path, source)), [])
                )
        if places.journey_folder is not None:
            test_places.append(self.journeys(places.journey_folder, places.journeys_title, files, modules))
        return test_places

    def journeys(self, folder: str, title: str | None, files: dict[str, str], modules: dict[str, Module]) -> TestPlace:
        """The journey tests: they open the Phone page in a browser, against the program they drive, so they reach the
        Phone page and every module that program reaches, used or used by what it uses."""
        count = sum(typescript_tests(self.git.text(blob)) for path, blob in files.items() if path.startswith(folder))
        reaches = {PHONE_PAGE}
        fakes: set[str] = set()
        if JOURNEYS_DRIVE in files:
            to_visit = python_uses(JOURNEYS_DRIVE, self.git.text(files[JOURNEYS_DRIVE]))
            while to_visit:
                module = to_visit.pop()
                if module not in reaches:
                    reaches.add(module)
                    to_visit |= modules[module].uses if module in modules else set()
            # It builds on the startups, which put in the fakes it runs with.
            to_read, read = [JOURNEYS_DRIVE], set()
            while to_read:
                path = to_read.pop()
                if path not in read:
                    read.add(path)
                    fakes |= self.fakes_imported(path, files)
                    to_read += [
                        startup
                        for node in ast.walk(self.tree(files[path]))
                        if isinstance(node, ast.ImportFrom)
                        and (node.module or "").startswith("voicewell.startups.")
                        and (startup := python_file(node.module or "", files)) is not None
                    ]
        return TestPlace(folder, title, count, sorted(reaches), sorted(fakes))

    def fakes_imported(self, path: str, files: dict[str, str]) -> set[str]:
        """The fakes among the names a Python file imports from voicewell, followed through the modules that offer
        them to where each is defined."""
        fakes = set()
        for node in ast.walk(self.tree(files[path])):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == "voicewell":
                fakes |= {alias.name for alias in node.names if self.is_fake(node.module, alias.name, files)}
        return fakes

    def is_fake(self, module: str, name: str, files: dict[str, str]) -> bool:
        """Whether `name`, imported from `module`, is a fake: a class of some port's `fake.py`, reached through the
        imports that offer it on, or a lazy offer naming where it is defined, as the Bench's `__init__.py` makes."""
        path = python_file(module, files)
        if path is None:
            return False
        for node in self.tree(files[path]).body:
            match node:
                case ast.ClassDef(name=defined) if defined == name:
                    return path.endswith("/fake.py") and stands_in(node)
                case ast.ImportFrom(module=source, level=0, names=names) if source:
                    if any((alias.asname or alias.name) == name for alias in names):
                        original = next(alias.name for alias in names if (alias.asname or alias.name) == name)
                        return self.is_fake(source, original, files)
                case ast.Assign(value=ast.Dict(keys=keys, values=values)):
                    for key, value in zip(keys, values, strict=True):
                        if (
                            isinstance(key, ast.Constant)
                            and key.value == name
                            and isinstance(value, ast.Constant)
                            and isinstance(value.value, str)
                            and value.value.startswith("voicewell.")
                        ):
                            return self.is_fake(value.value, name, files)
                case _:
                    pass
        return False


def module_map_page(catalogue: dict[str, Any], snapshots: list[Snapshot], timings: dict[str, Any]) -> str:
    """The whole page, self-contained: the template with the hand-written list, the measured numbers and the saved test
    timings in it. The snapshots run newest first, today's first; the page opens comparing today with the merge just
    before it."""
    data = {
        "catalogue": catalogue,
        "snapshots": [snapshot.as_data() for snapshot in snapshots],
        "today_index": 0,
        "first_compared_index": 1,
        # The modules drawn beside the layers, as programs of their own.
        "drawn_apart": [PHONE_PAGE],
        # How long each place's tests took in the last passing check run, empty until the checks have saved one.
        "timings": timings,
    }
    # Escaped so no description can close the page's script early.
    embedded = json.dumps(data, sort_keys=True, ensure_ascii=False).replace("</", "<\\/")
    return PAGE_TEMPLATE.read_text().replace("/*DATA*/null", embedded)


if __name__ == "__main__":
    match sys.argv[1:]:
        case []:
            catalogue = tomllib.loads(CATALOGUE.read_text())
            with Git(ROOT) as git:
                measurer = Measurer(git)
                snapshots = [measurer.snapshot(commit) for commit in history(git)]
            PAGE.write_text(module_map_page(catalogue, snapshots, saved_timings()))
            print(PAGE)
        case _:
            sys.exit("Usage: module_map.py  (writes the Module map's page and prints where)")
