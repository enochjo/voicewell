import re
from collections.abc import Iterator
from pathlib import PurePath

_WORD = re.compile(r"\w+(?:['’]\w+)*")
_HASH = re.compile(r"(?:^|\s)#(?:\s|$)")
_SLASHES = re.compile(r"(?:^|\s)//(?:\s|$)")
_COMMENTS = {
    **dict.fromkeys((".toml", ".yml", ".sh", ""), _HASH),
    ".jsonc": _SLASHES,
    ".css": re.compile(r"/\*"),
    ".html": re.compile("<!--"),
    ".sql": re.compile("--"),
    ".swift": _SLASHES,
    ".txt": _HASH,
}
_STARTS_A_COMMENT = re.compile(r"\s*(?://|/\*)")
_SETTINGS = {".toml", ".ini", ".json", ".jsonc", ".yml", ".ts"}
_QUIETS = re.compile(
    r"per-file-ignores|continue-on-error|\|\| true|set \+e|:\s*\"off\""
    r"|^(?:extend-)?(?:ignore|exclude|unfixable)\s*="
    r"|^(?:ignore_errors|ignore_missing_imports|disable_error_code|follow_imports|ignore_imports)\s*="
    r"|^\"(?:overrides|ignore|ignoreDependencies|ignoreIssues|exclude)\"\s*:"
)
_ACCEPTED: dict[tuple[str, str], str] = {
    (
        "lint/ruff.toml",
        "[lint.per-file-ignores]",
    ): "the real clock reads the time, as no other file may, and a test or fake offers many names",
    ("lint/mypy.ini", "ignore_missing_imports = True"): "each library named above it publishes no types",
    (
        "lint/biome-settings.json",
        '"overrides": [',
    ): "each rule there bends for the one file that does the job, or is for one page alone",
    (
        "lint/stylelint.json",
        '"overrides": [',
    ): "only tokens.css may write a raw value, and only the Phone page is held edge to edge",
}
_WORDS = {"Runpod": "RunPod", "provisional": "partial"}
_MISNAMED = re.compile(rf"(?<![a-z])({'|'.join(_WORDS)})(?![a-z])")
_ENTRY = ("source scripts/shared_shell/entry.sh", "match_lock_files")
_GIT_HOOKS = PurePath("scripts/git-hooks")
_QUOTED = re.compile(r"\"(?:\\.|[^\"\\])*\"|'[^']*'")
_REPLACES_THE_SHELL = re.compile(
    r"(?:^|&&|\|\||[;&{)!]|\b(?:if|elif|then|else|while|until|do))\s*"
    r"(?:\w+=\S*\s+)*\bexec\s+(?!\s|&?[0-9]*[<>]|\{\w+\}[<>])"
)
_KEEPS_EMAILS_OUT_OF_THE_LOG = {"desk"}
_RUN_BY_OTHER_PROGRAMS = {"build-phone-page", "build-viewer", "what-changed"}
_NEVER_RUN = re.compile(r"\.test\.tsx$|\.spec\.\w+$|_test\.py$")


def is_test(path: PurePath) -> bool:
    return re.search(r"^src/voicewell/test_|(^|/)test_[^/]*$|/fake\.py$|\.test\.[^/]*$", str(path)) is not None


def refusals(path: PurePath, body: str) -> Iterator[str]:
    if _NEVER_RUN.search(path.name):
        yield f"{path}:1: tests: Nothing runs a test of this name. Call it test_*.py or *.test.ts"
    mark = _COMMENTS.get(path.suffix)
    is_settings = path.suffix in _SETTINGS and path.parts[0] in {path.name, ".github", "lint", "scripts"}
    lines = body.splitlines()
    for place, line in enumerate(map(str.strip, lines), 1):
        if mark is not None and mark.search(line):
            yield f"{path}:{place}: comments: Delete this comment. Fix what it excuses, or put the decision in a decision record"
        if is_settings and _QUIETS.search(line) and (str(path), line) not in _ACCEPTED:
            yield f"{path}:{place}: silencers: This quiets a tool. Mend what it says instead"
        for named in _MISNAMED.findall(line) if path.parts[0] != "lint" else ():
            yield f"{path}:{place}: words: Say {_WORDS[named]}, not {named}, as GLOSSARY.md does"
    if _is_entry_command(path):
        yield from _unlogged(path, lines)
    most = 600 if is_test(path) else 400
    if path.suffix in {".py", ".ts", ".tsx"} and len(lines) > most:
        yield f"{path}:1: length: {len(lines)} lines, over {most}. Split the file by subject"
    words = len(_WORD.findall(body)) if path.match("docs/adr/*.md") else 0
    if words > 250:
        yield f"{path}:1: adrs: {words} words, over 250. Keep the decision and why it was made"


def comments_below_the_top(path: PurePath, generated: str) -> Iterator[str]:
    top, _, below = generated.partition("\n\n")
    for place, line in enumerate(below.splitlines(), top.count("\n") + 3):
        if _STARTS_A_COMMENT.match(line):
            yield f"{path}:{place}: comments: Take this comment out of what generates the file. Only its top says what it is"


def _unlogged(path: PurePath, lines: list[str]) -> Iterator[str]:
    may_be_indented = path.parent == _GIT_HOOKS
    steps = set(map(str.strip, lines) if may_be_indented else lines)
    line, mend = ("line", "Add it") if may_be_indented else ("unindented line", "Run it outside any subshell")
    for step in _ENTRY:
        if step not in steps:
            yield f"{path}:1: entry-commands: No {line} is `{step}`, so this installs nothing or goes unlogged. {mend}"
    for place, line in enumerate(lines, 1):
        if _REPLACES_THE_SHELL.search(_QUOTED.sub("''", line)):
            yield (
                f"{path}:{place}: entry-commands: This exec replaces the shell that logs how the command went. "
                "Run the program without exec"
            )


def _is_entry_command(path: PurePath) -> bool:
    by_name = path.parent in {PurePath("scripts"), _GIT_HOOKS} and not path.suffix
    return by_name and path.name not in _KEEPS_EMAILS_OUT_OF_THE_LOG | _RUN_BY_OTHER_PROGRAMS
