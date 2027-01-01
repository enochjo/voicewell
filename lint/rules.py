import re
from collections.abc import Iterator, Mapping, Sequence
from pathlib import PurePath

from lint.left_off import LEFT_OFF

_PLAYED = frozenset({"faked_voicewell", "played_phone", "trials"})
_WORD = re.compile(r"\w+(?:['’]\w+)*")
_HASH = re.compile(r"(?:^|\s)#(?:\s|$)")
_SLASHES = re.compile(r"(?:^|\s)//(?:\s|$)")
_COMMENTS: Mapping[str, re.Pattern[str]] = {
    **dict.fromkeys((".toml", ".yml", ".sh", ""), _HASH),
    ".jsonc": _SLASHES,
    ".css": re.compile(r"/\*"),
    ".html": re.compile(r"<!--"),
    ".sql": re.compile(r"--"),
    ".txt": _HASH,
}
_STARTS_A_COMMENT = re.compile(r"\s*(?://|/\*)")
_SETTINGS = frozenset({".toml", ".ini", ".json", ".jsonc", ".yml", ".ts"})
_QUIETS = re.compile(
    r"per-file-ignores|continue-on-error|\|\| true|set \+e|:\s*\"off\""
    r"|^(?:extend-)?(?:ignore|exclude|unfixable)\s*="
    r"|^(?:ignore_errors|ignore_missing_imports|disable_error_code|follow_imports|ignore_imports)\s*="
    r"|^\"(?:overrides|ignore|ignoreDependencies|ignoreIssues|exclude)\"\s*:"
)
_TURNS_OFF = re.compile(r"\"([\w-]+)\"(?:: \"off\")?,?")
_SAYS_WHY_A_RULE_IS_OFF = frozenset({"lint/ruff.toml", "lint/biome-settings.json"})
_ACCEPTED: Mapping[tuple[str, str], str] = {
    ("lint/ruff.toml", "ignore = ["): "every other rule is on, and lint/left_off.py says why each of these is not",
    (
        "lint/ruff.toml",
        "[lint.per-file-ignores]",
    ): "each file named there does the one job its rule is about, or only looks as if it breaks it",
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
_RETIRED: Mapping[re.Pattern[str], str] = {
    re.compile(r"(?<![a-z])Runpod(?![a-z])"): "RunPod",
    re.compile(r"\b(?:remembered|saved)\s+voices?\b", re.IGNORECASE): "Remembered people",
    re.compile(r"\bMy language\b"): "Language",
}
_ENTRY = ("source scripts/shared_shell/entry.sh", "match_lock_files")
_GIT_HOOKS = PurePath("scripts/git-hooks")
_QUOTED = re.compile(r"\"(?:\\.|[^\"\\])*\"|'[^']*'")
_REPLACES_THE_SHELL = re.compile(
    r"(?:^|&&|\|\||[;&{)!]|\b(?:if|elif|then|else|while|until|do))\s*"
    r"(?:\w+=\S*\s+)*\bexec\s+(?!\s|&?[0-9]*[<>]|\{\w+\}[<>])"
)
_KEEPS_EMAILS_OUT_OF_THE_LOG = frozenset({"desk"})
_INSTALLS_FOR_THOSE_WHO_ONLY_RUN_VOICEWELL = frozenset({"run-at-home"})
_RUN_BY_OTHER_PROGRAMS = frozenset({"build-phone-page", "what-changed"})
_MOST_LINES, _MOST_LINES_OF_A_TEST = 400, 600
_MOST_WORDS_OF_A_RECORD = 150
_NEVER_RUN = re.compile(r"\.test\.tsx$|\.spec\.\w+$|_test\.py$")


def is_test(path: PurePath) -> bool:
    return re.search(r"^src/voicewell/test_|(^|/)test_[^/]*$|/fake\.py$|\.test\.[^/]*$", str(path)) is not None


def stands_in(path: PurePath) -> bool:
    return path.parts[0] != "src" or is_test(path) or not _PLAYED.isdisjoint(path.parts)


def refusals(path: PurePath, body: str) -> Iterator[str]:
    if _NEVER_RUN.search(path.name):
        yield f"{path}:1: tests: Nothing runs a test of this name. Call it test_*.py or *.test.ts"
    lines = body.splitlines()
    yield from _commented(path, lines)
    yield from _silenced(path, lines)
    yield from _misnamed(path, body)
    yield from _too_long(path, body)
    if _is_entry_command(path):
        yield from _unlogged(path, lines)


def _commented(path: PurePath, lines: Sequence[str]) -> Iterator[str]:
    mark = _COMMENTS.get(path.suffix)
    for place, line in enumerate(lines, 1):
        if mark is not None and mark.search(line.strip()):
            yield f"{path}:{place}: comments: Delete this comment. Fix what it excuses, or put the decision in a decision record"


def _silenced(path: PurePath, lines: Sequence[str]) -> Iterator[str]:
    if path.suffix not in _SETTINGS or path.parts[0] not in {path.name, ".github", "lint", "scripts"}:
        return
    for place, line in enumerate(map(str.strip, lines), 1):
        if _QUIETS.search(line) and (str(path), line) not in _ACCEPTED and not _is_left_off(path, line):
            yield f"{path}:{place}: silencers: This quiets a tool. Mend what it says instead"
    if str(path) == "lint/ruff.toml":
        yield from _off_without_a_reason(path, lines)


def _misnamed(path: PurePath, body: str) -> Iterator[str]:
    if path.parts[0] == "lint":
        return
    for retired, name in _RETIRED.items():
        for found in retired.finditer(body):
            place, was = body.count("\n", 0, found.start()) + 1, " ".join(found[0].split())
            yield f"{path}:{place}: words: Say {name}, not {was}, as GLOSSARY.md does"


def _too_long(path: PurePath, body: str) -> Iterator[str]:
    lines = len(body.splitlines())
    most = _MOST_LINES_OF_A_TEST if is_test(path) else _MOST_LINES
    if path.suffix in {".py", ".ts", ".tsx"} and lines > most:
        yield f"{path}:1: length: {lines} lines, over {most}. Split the file by subject"
    words = len(_WORD.findall(body)) if path.match("docs/adr/*.md") else 0
    if words > _MOST_WORDS_OF_A_RECORD:
        yield f"{path}:1: adrs: {words} words, over {_MOST_WORDS_OF_A_RECORD}. Keep the decision and why it was made"


def _is_left_off(path: PurePath, line: str) -> bool:
    named = _TURNS_OFF.fullmatch(line)
    return str(path) in _SAYS_WHY_A_RULE_IS_OFF and named is not None and named[1] in LEFT_OFF


def _off_without_a_reason(path: PurePath, lines: Sequence[str]) -> Iterator[str]:
    start = lines.index("ignore = [") if "ignore = [" in lines else len(lines)
    for place, line in enumerate(lines[start + 1 :], start + 2):
        if line == "]":
            return
        if not _is_left_off(path, line.strip()):
            yield f"{path}:{place}: silencers: Mend what this rule says, or give the reason it is off in lint/left_off.py"


def comments_below_the_top(path: PurePath, generated: str) -> Iterator[str]:
    top, _, below = generated.partition("\n\n")
    for place, line in enumerate(below.splitlines(), top.count("\n") + 3):
        if _STARTS_A_COMMENT.match(line):
            yield f"{path}:{place}: comments: Take this comment out of what generates the file. Only its top says what it is"


def _unlogged(path: PurePath, lines: Sequence[str]) -> Iterator[str]:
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
    unlogged = _KEEPS_EMAILS_OUT_OF_THE_LOG | _INSTALLS_FOR_THOSE_WHO_ONLY_RUN_VOICEWELL | _RUN_BY_OTHER_PROGRAMS
    return by_name and path.name not in unlogged
