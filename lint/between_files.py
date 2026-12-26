import re
from collections.abc import Iterator, Mapping
from os.path import normpath
from pathlib import PurePath

from lint.rules import is_test

_READ = re.compile(r"\b(?:tokenNumber|motionTime)\(\s*\"(--[\w-]+)\"")
_SET = re.compile(r"\bsetProperty\(\s*\"(--[\w-]+)\"")
_STYLED = re.compile(r"\bvar\(\s*(--[\w-]+)")
_IMPORTED = re.compile(r"\b(?:from|import)\s*\(?\s*\"(\.[^\"]+)\"")
_SPEAKER_STYLED = re.compile(r"^\.speaker-(\d+)\b", re.MULTILINE)
_SPEAKER_COLOURS = re.compile(r"\bSPEAKER_COLOURS = (\d+)")
_DECLARED_TOKEN = re.compile(r"(?:^|[;{\s])(--[\w-]+)\s*:")
_NAMED_TOKEN = re.compile(r"[\"'](--[\w-]+)[\"']")
PAGE = "phone_page/page/src"
VIEWER = "src/voicewell/benchmark/viewer/page"
_DOOR = f"{PAGE}/shown_elsewhere"
_SHARED = frozenset({"look", "parts"})
_MAY_USE: Mapping[str, set[str]] = {
    "wire": set(),
    "look": set(),
    "core": {"wire"},
    "world": {"wire", "core", "look"},
    "parts": {"core", "look", "world"},
    "account": {"core", "look", "world", "parts"},
    "start": {"core", "look", "world", "parts", "account"},
    "session": {"core", "look", "world", "parts", "account"},
}
_LONG = 40
_ADDRESS = re.compile(r"(https://[^\s\"'`<>\\{}$()|,;]+)(?=[\s\"'`)|,;]|$)", re.MULTILINE)
_STANDS_IN = re.compile(r"(?:^|/)(?:faked|played)[_./]")
_DOCUMENTS = frozenset({".md", ".html"})
_DECLARED = re.compile(r"^[ \t]*(?:export\s+)?(?:type|interface)\s+(\w+)\s*(?=[<={]|extends\b)", re.MULTILINE)
_DECLARED_IN_PYTHON = re.compile(r"^(?:class|type)\s+_*(\w+)\s*(?=[(:\[=])", re.MULTILINE)


def clashes(page: Mapping[PurePath, str]) -> Iterator[str]:
    styles = {path: body for path, body in page.items() if path.suffix == ".css" and path.name != "tokens.css"}
    code = {path: body for path, body in page.items() if path.suffix in {".ts", ".tsx"}}
    yield from _tokens_in_both(styles, code=code)
    yield from _tokens_never_declared(page, code=code)
    yield from _names_declared_twice(_DECLARED, code)
    yield from _imported_out_of_order(code)
    yield from _shared_with_nobody(code)
    yield from _voices_without_a_colour(styles, code=code)


def same_names_in_a_folder(python: Mapping[PurePath, str]) -> Iterator[str]:
    folders: dict[PurePath, dict[PurePath, str]] = {}
    for path, body in python.items():
        folders.setdefault(path.parent, {})[path] = body
    for files in folders.values():
        yield from _names_declared_twice(_DECLARED_IN_PYTHON, files)


def past_the_door(viewer: Mapping[PurePath, str]) -> Iterator[str]:
    for named, path, line in _found(_IMPORTED, viewer):
        place = normpath(path.parent / named)
        if place.startswith("phone_page/") and place != _DOOR:
            yield f"{path}:{line}: folders: Draw the real Phone page through its one door, {_DOOR}.ts"


def _imported_out_of_order(code: Mapping[PurePath, str]) -> Iterator[str]:
    for path in code:
        if _folder(path) != path.name and _folder(path) not in _MAY_USE:
            yield f"{path}:1: folders: Say what {_folder(path)}/ may import, in _MAY_USE of lint/between_files.py"
    for named, path, line in _found(_IMPORTED, code):
        user = _folder(path)
        used = PurePath(normpath(path.parent / named))
        if user == path.name or user not in _MAY_USE:
            continue
        inside = used.relative_to(PAGE) if used.is_relative_to(PAGE) else used
        if inside.parts[0] != user and inside.parts[0] not in _MAY_USE[user]:
            yield f"{path}:{line}: folders: {user}/ may not import {inside}. Move what both need to a folder they share"


def _shared_with_nobody(code: Mapping[PurePath, str]) -> Iterator[str]:
    users: dict[PurePath, set[str]] = {}
    for named, path, _ in _found(_IMPORTED, code):
        users.setdefault(PurePath(normpath(path.parent / named)), set()).add(_folder(path))
    for path in code:
        folders = users.get(path.with_suffix(""), set())
        if _folder(path) in _SHARED and len(folders) == 1 and _folder(path) not in folders:
            yield f"{path}:1: folders: Only {''.join(folders)}/ uses this. Move it there"


def _voices_without_a_colour(styles: Mapping[PurePath, str], *, code: Mapping[PurePath, str]) -> Iterator[str]:
    drawn = {int(number) for number, _, _ in _found(_SPEAKER_STYLED, styles)}
    for given, path, line in _found(_SPEAKER_COLOURS, code):
        if drawn != set(range(1, int(given) + 1)):
            yield f"{path}:{line}: looks: This gives Voices {given} colours, but the styles have .speaker-N for {sorted(drawn)}"


def _folder(path: PurePath) -> str:
    return path.relative_to(PAGE).parts[0]


def _tokens_in_both(styles: Mapping[PurePath, str], *, code: Mapping[PurePath, str]) -> Iterator[str]:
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


def _tokens_never_declared(page: Mapping[PurePath, str], *, code: Mapping[PurePath, str]) -> Iterator[str]:
    sheets = {path: body for path, body in page.items() if path.suffix == ".css"}
    known = {token for token, _, _ in (*_found(_DECLARED_TOKEN, sheets), *_found(_SET, code))}
    for token, path, line in (*_found(_STYLED, page), *_found(_NAMED_TOKEN, code)):
        if token not in known:
            yield f"{path}:{line}: looks: No stylesheet declares {token}, so this reads as nothing. Name one that is there"


def lines_kept_twice(shell: Mapping[PurePath, str]) -> Iterator[str]:
    first: dict[str, tuple[PurePath, int]] = {}
    for path, body in shell.items():
        for number, line in enumerate(map(str.strip, body.splitlines()), 1):
            kept_in, at = first.setdefault(line, (path, number))
            if len(line) >= _LONG and kept_in != path:
                yield f"{path}:{number}: names: {kept_in}:{at} has the same line. Keep it in one script that both run"


def addresses_kept_twice(files: Mapping[PurePath, str]) -> Iterator[str]:
    first: dict[str, tuple[PurePath, int]] = {}
    source = {
        path: body
        for path, body in files.items()
        if path.suffix not in _DOCUMENTS and not is_test(path) and not _STANDS_IN.search(str(path))
    }
    for address, path, line in _found(_ADDRESS, source):
        kept_in, at = first.setdefault(address, (path, line))
        if kept_in != path:
            yield f"{path}:{line}: names: {kept_in}:{at} keeps {address} too. Keep it in one, and read it from there"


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
