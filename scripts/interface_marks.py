"""TypeScript generated from a Python definition, marked as its program's interface: every export it declares is
@public, so other programs and the tests beside it may import it (CODING_STANDARDS.md, Every program is a seam)."""

import re

EXPORT = re.compile(r"^export (?:async )?(?:function|const|let|class|interface|type|enum) ")


def marked_public(typescript: str) -> str:
    """`typescript` with each export's doc comment starting with @public, or a doc comment of only that added."""
    lines = typescript.split("\n")
    marked: list[str] = []
    for line in lines:
        if EXPORT.match(line):
            if marked and marked[-1].rstrip().endswith("*/"):
                start = max(at for at, kept in enumerate(marked) if kept.lstrip().startswith("/**"))
                marked[start] = marked[start].replace("/**", "/** @public", 1)
            else:
                marked.append("/** @public */")
        marked.append(line)
    return "\n".join(marked)
