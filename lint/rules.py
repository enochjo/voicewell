import re
from collections.abc import Iterator
from pathlib import PurePath

_WORD = re.compile(r"\w+(?:['’]\w+)*")
_HASH = re.compile(r"(?:^|\s)#(?:\s|$)")
_COMMENTS = {".toml": _HASH, ".yml": _HASH, "": _HASH, ".css": re.compile(r"/\*"), ".html": re.compile("<!--")}
_QUIETS = re.compile(
    r"per-file-ignores|continue-on-error|\|\| true|set \+e|:\s*\"off\""
    r"|^(?:extend-)?(?:ignore|exclude|unfixable)\s*="
    r"|^(?:ignore_errors|ignore_missing_imports|disable_error_code|follow_imports|ignore_imports)\s*="
    r"|^\"(?:overrides|ignore|ignoreDependencies|ignoreIssues|exclude)\"\s*:"
)


def is_test(path: PurePath) -> bool:
    """Whether it's a test, or a fake that tests use."""
    return re.search(r"^test_|^fake\.py$|\.test\.", path.name) is not None


def refusals(path: PurePath, body: str) -> Iterator[str]:
    """What our own rules refuse in a file, each with its line and how to mend it."""
    mark = _COMMENTS.get(path.suffix)
    is_settings = path.suffix in {".toml", ".json", ".jsonc", ".yml", ".ts"} and path.parts[0] in {path.name, ".github"}
    lines = body.splitlines()
    for place, line in enumerate(map(str.strip, lines), 1):
        if mark is not None and mark.search(line):
            yield f"{path}:{place}: comments: Delete this comment. Say it with a better name or in a document"
        if is_settings and _QUIETS.search(line):
            yield f"{path}:{place}: silencers: This quiets a tool. Mend what it says instead"
    most = 600 if is_test(path) else 400
    if path.suffix in {".py", ".ts", ".tsx"} and len(lines) > most:
        yield f"{path}:1: length: {len(lines)} lines, over {most}. Split the file by subject"
    words = len(_WORD.findall(body)) if path.match("docs/adr/*.md") else 0
    if words > 250:
        yield f"{path}:1: adrs: {words} words, over 250. Keep the decision and why it was made"
