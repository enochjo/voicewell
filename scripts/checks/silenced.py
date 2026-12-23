"""The silencers check: fails, naming each, when a comment tells a check to pass over a line without saying why. Biome
holds its own silencers to the same."""

import io
import re
import sys
import tokenize

from checkout import ROOT, is_shell_script, kept_files

# What each silencer looks like, up to where its reason starts.
PYTHON = re.compile(r"#\s*(?:noqa(?::\s*[A-Z]+\d+(?:[,\s]+[A-Z]+\d+)*)?|type:\s*ignore(?:\[[^\]]*\])?)")
SHELL = re.compile(r"#\s*shellcheck\s+disable=[\w,]+")
SCRIPT = re.compile(
    r"(?://|/\*)\s*(?:@ts-(?:ignore|expect-error|nocheck)|stylelint-disable(?:-next-line|-line)?[ \w/,-]*?(?=--|\*/))"
)
SCRIPTS = (".ts", ".tsx", ".mjs", ".css")


def comments_of(path: str) -> list[tuple[int, str]]:
    """Each line of `path` that may hold a silencer: in Python its comments alone, elsewhere every line."""
    source = (ROOT / path).read_text()
    if path.endswith(".py"):
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        return [(token.start[0], token.string) for token in tokens if token.type == tokenize.COMMENT]
    return list(enumerate(source.splitlines(), start=1))


def silencer_in(path: str) -> re.Pattern[str] | None:
    if path.endswith(".py"):
        return PYTHON
    if path.endswith(SCRIPTS):
        return SCRIPT
    return SHELL if is_shell_script(path) else None


def without_a_reason(path: str) -> list[str]:
    silencer = silencer_in(path)
    if silencer is None:
        return []
    return [
        f"{path}:{line}: {found[0].strip()} says no reason"
        for line, comment in comments_of(path)
        for found in silencer.finditer(comment)
        if not re.search(r"\w", silencer.sub("", comment[found.end() :]))
    ]


if __name__ == "__main__":
    breaches = [breach for path in kept_files() for breach in without_a_reason(path)]
    print("\n".join(breaches))
    sys.exit(1 if breaches else 0)
