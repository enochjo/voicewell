import re
from collections.abc import Iterable, Iterator, Mapping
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
_OF_A_STYLE = re.compile(r"\.(-?[A-Za-z_][\w-]*)(?=[^{}]*\{)")
_PLAIN_PART = re.compile(r"\"[^\"\n]*\"|/\*.*?\*/|:\s[^;{}]*;", re.DOTALL)
_WORD = re.compile(r"[\w-]+")
_BEGINS_A_WORD = re.compile(r"([\w-]+-)\$\{")
_ENDS_A_WORD = re.compile(r"\}(-[\w-]+)")
_DECLARED_AT_ONCE = re.compile(r"^\s+(--[\w-]+)\s*:", re.MULTILINE)
_NAMES_A_TOKEN = re.compile(r"(?:\bvar\(\s*|[\"'`]|@property )(--[\w-]+)")
_SCRIPT = re.compile(
    r"(<script\b[^>]*>[^<]*|\son[a-z]+\s*=|<style\b|<iframe\b|<object\b|<embed\b|\sstyle\s*=|javascript:)",
    re.IGNORECASE,
)
_OPENS_THE_PAGE = '<script type="module" src="/src/page.tsx">'
_PAGES = frozenset({"index.html", "about/index.html"})
_READ_BY_A_TOOL = frozenset({".ts", ".tsx", ".css", ".html", ".json", ".svg", ".png"})
PAGE = "phone_page/page/src"
_SITE = PurePath("phone_page/page")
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
_NAMES_A_SITE = re.compile(r"[\"']([a-z\d][a-z\d-]*\.(?:ai|app|com|dev|io|net|org|stream))[\"']")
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


def on_the_page(files: Mapping[PurePath, str]) -> Iterator[str]:
    site = {path: body for path, body in files.items() if path.is_relative_to(_SITE)}
    yield from clashes({path: body for path, body in site.items() if path.is_relative_to(PAGE)})
    yield from _unread(files)
    yield from _worn_by_nothing(site)
    yield from _scripted(site)


def _unread(paths: Iterable[PurePath]) -> Iterator[str]:
    for path in paths:
        if path.is_relative_to("phone_page") and path.suffix not in _READ_BY_A_TOOL:
            yield f"{path}:1: files: No tool checks a {path.suffix} file of the page. Write it as .ts, .tsx or .css"


def _worn_by_nothing(site: Mapping[PurePath, str]) -> Iterator[str]:
    styles = {path: body for path, body in site.items() if path.suffix == ".css"}
    drawn = {path: body for path, body in site.items() if path.suffix in {".ts", ".tsx", ".html"}}
    words = {word for body in drawn.values() for word in _WORD.findall(body)}
    begins = {begun for begun, _, _ in _found(_BEGINS_A_WORD, drawn)}
    ends = {ended for ended, _, _ in _found(_ENDS_A_WORD, drawn)}
    selectors = {path: _PLAIN_PART.sub(_blank, body) for path, body in styles.items()}
    for name, path, line in _found(_OF_A_STYLE, selectors):
        is_put_together = any(name.startswith(begun) for begun in begins) or any(
            name.endswith(ended) and name.removesuffix(ended) in words for ended in ends
        )
        if name not in words and not is_put_together:
            yield f"{path}:{line}: looks: Nothing drawn has the class {name}. Take its style out"
    named = {token for token, _, _ in _found(_NAMES_A_TOKEN, site)}
    for token, path, line in _found(_DECLARED_AT_ONCE, styles):
        if token not in named:
            yield f"{path}:{line}: looks: Nothing uses {token}. Take it out"


def _scripted(site: Mapping[PurePath, str]) -> Iterator[str]:
    pages = {path: body for path, body in site.items() if path.suffix == ".html"}
    for path in pages:
        if str(path.relative_to(_SITE)) not in _PAGES:
            yield f"{path}:1: files: The page is index.html and what core/ draws in it. Draw this from core/"
    for found, path, line in _found(_SCRIPT, pages):
        if not (path == _SITE / "index.html" and found.strip() == _OPENS_THE_PAGE):
            yield f"{path}:{line}: files: This runs or styles something out of lint's sight. Write it in src/, where page.tsx starts it"


def _blank(found: re.Match[str]) -> str:
    return re.sub(r"[^\n]", " ", found[0])


def same_names_in_a_folder(python: Mapping[PurePath, str]) -> Iterator[str]:
    folders: dict[PurePath, dict[PurePath, str]] = {}
    for path, body in python.items():
        folders.setdefault(path.parent, {})[path] = body
    for files in folders.values():
        yield from _names_declared_twice(_DECLARED_IN_PYTHON, files)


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
    for site, path, line in _found(_NAMES_A_SITE, source):
        for other, body in source.items():
            if other != path and site in body:
                at = body.count("\n", 0, body.index(site)) + 1
                yield f"{other}:{at}: names: {path}:{line} keeps {site} already. Read it from there"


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
