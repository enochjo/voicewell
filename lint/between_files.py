import re
from collections.abc import Iterator, Mapping
from pathlib import PurePath

_READ = re.compile(r"\b(?:tokenNumber|motionTime)\(\s*\"(--[\w-]+)\"")
_SET = re.compile(r"\bsetProperty\(\s*\"(--[\w-]+)\"")
_STYLED = re.compile(r"\bvar\(\s*(--[\w-]+)")
_DECLARED = re.compile(r"^[ \t]*(?:export\s+)?(?:type|interface)\s+(\w+)\s*(?=[<={]|extends\b)", re.MULTILINE)
_DECLARED_IN_PYTHON = re.compile(r"^(?:class|type)\s+_*(\w+)\s*(?=[(:\[=])", re.MULTILINE)


def clashes(page: Mapping[PurePath, str]) -> Iterator[str]:
    styles = {path: body for path, body in page.items() if path.suffix == ".css" and path.name != "tokens.css"}
    code = {path: body for path, body in page.items() if path.suffix in {".ts", ".tsx"}}
    yield from _tokens_in_both(styles, code)
    yield from _names_declared_twice(_DECLARED, code)


def same_names_in_a_folder(python: Mapping[PurePath, str]) -> Iterator[str]:
    folders: dict[PurePath, dict[PurePath, str]] = {}
    for path, body in python.items():
        folders.setdefault(path.parent, {})[path] = body
    for files in folders.values():
        yield from _names_declared_twice(_DECLARED_IN_PYTHON, files)


def _tokens_in_both(styles: Mapping[PurePath, str], code: Mapping[PurePath, str]) -> Iterator[str]:
    styled: dict[str, str] = {}
    for token, path, line in _found(_STYLED, styles):
        styled.setdefault(token, f"{path}:{line}")
    set_by_the_page = {token for token, _, _ in _found(_SET, code)}
    for token, path, line in _found(_READ, code):
        if token in styled and token not in set_by_the_page:
            yield (
                f"{path}:{line}: looks: {styled[token]} uses {token} too. "
                "Read its value here from the element as drawn, or keep it in one of the two"
            )


def _names_declared_twice(declared: re.Pattern[str], code: Mapping[PurePath, str]) -> Iterator[str]:
    first: dict[str, tuple[PurePath, int]] = {}
    for name, path, line in _found(declared, code):
        declared_in, at = first.setdefault(name, (path, line))
        if declared_in != path:
            yield f"{path}:{line}: names: {declared_in}:{at} declares {name} too. Name each for its own job, or keep one"


def _found(sought: re.Pattern[str], files: Mapping[PurePath, str]) -> Iterator[tuple[str, PurePath, int]]:
    for path, body in files.items():
        for match in sought.finditer(body):
            yield match[1], path, body.count("\n", 0, match.start(1)) + 1
