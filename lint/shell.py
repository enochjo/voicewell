import re
from collections.abc import Iterator, Mapping, Sequence
from pathlib import PurePath

from lint.let_off import LET_OFF, let_off_for

_STOPS = "set -euo pipefail"
_IS_SOURCED = PurePath("scripts/shared_shell")
_GOES_ON = re.compile(r"\|\|\s*(?:true|:|echo\b.*|printf\b.*)(?=\s|$|[;)}])|\bset \+e\b|;\s*true\s*$")
_MEETS_A_FAILURE = re.compile(r"^\s*(?:el)?if !\s+(?!\[)")
_TELLS_OF_IT = re.compile(r"\b(?:exit|return|entry_\w+|failed=|raise)\b|\bfailed=")
_ANOTHER_LANGUAGE = re.compile(
    r"\b(?:python[\d.]*|node|perl|ruby|php|osascript)\b[^|;&]*?(?:\s-(?:\s|$|[a-zA-Z]*[ceE]\b)|<<)"
)
_ASKS_A_SUPPLIER = re.compile(r"(?<![\w\"-])(?:curl|wget|nc|http|aws|flyctl|gh)\s")


def shell_past_its_job(shell: Mapping[PurePath, str]) -> Iterator[str]:
    needed = set[str]()
    for path, body in shell.items():
        for place, line, says in _breaches(path, body):
            excused = [each for each in let_off_for("shell") if _is_of(each, path=path, line=line)]
            needed.update(excused)
            if not excused:
                yield f"{path}:{place}: shell: {says}"
    for idle in let_off_for("shell").keys() - needed:
        yield f"{LET_OFF}:1: shell: Nothing needs `{idle}` any more. Take it out"


def _is_of(accepted: str, *, path: PurePath, line: str) -> bool:
    file, _, held = accepted.partition(": ")
    return file == str(path) and held in line


def _goes_on_after(lines: Sequence[str], place: int) -> bool:
    ends = next(
        (at for at, line in enumerate(lines[place:], place) if re.match(r"\s*(?:fi|else|elif)\b", line)), len(lines)
    )
    whole = "\n".join(lines[place - 1 : ends])
    return _MEETS_A_FAILURE.search(lines[place - 1]) is not None and _TELLS_OF_IT.search(whole) is None


def _breaches(path: PurePath, body: str) -> Iterator[tuple[int, str, str]]:
    lines = body.splitlines()
    if _STOPS not in map(str.strip, lines) and path.parent != _IS_SOURCED:
        yield 1, _STOPS, f"Where a step fails, this goes on as if it had worked. Say `{_STOPS}` on its second line"
    for place, line in enumerate(lines, 1):
        if _GOES_ON.search(line) or _goes_on_after(lines, place):
            yield (
                place,
                line,
                "A failure here is thrown away. Let it stop the script, or, where failing is an answer, say why in lint/let_off.toml",
            )
        if _ANOTHER_LANGUAGE.search(line):
            yield (
                place,
                line,
                "No check reads a program written inside a script. Write it as a file of its own, and run that",
            )
        if path.parts[0] == "scripts" and _ASKS_A_SUPPLIER.search(line):
            yield (
                place,
                line,
                "This asks a supplier past its port. Have a program of ours ask it, through its adapter, and run that program",
            )
