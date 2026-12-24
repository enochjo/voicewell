"""The tables' check: fails, naming each place, when SQL in one Python file names a database table that another makes. A
test may, as it may hold a database an older version made."""

import ast
import re
import sys

from checkout import ROOT, SEAM_TEST, kept_files

MADE = re.compile(r"\bCREATE TABLE (?:IF NOT EXISTS )?(\w+) ?\(")
NAMED = re.compile(r"\b(?:FROM|JOIN|INTO|UPDATE|REFERENCES|TABLE(?: IF (?:NOT )?EXISTS)?)\s+(\w+)")


def words_in(path: str) -> list[tuple[int, str]]:
    """Each piece of text in the Python file `path` that its code holds, with its line."""
    tree = ast.parse((ROOT / path).read_text(), filename=path)
    return [
        (node.lineno, node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]


if __name__ == "__main__":
    ours = [path for path in kept_files() if path.startswith("src/") and path.endswith(".py")]
    words = {path: words_in(path) for path in ours if not SEAM_TEST.search(path)}
    makers: dict[str, set[str]] = {}
    for path, texts in words.items():
        for _, text in texts:
            for table in MADE.findall(text):
                makers.setdefault(table, set()).add(path)
    breaches = {
        f"{path}:{line}: SQL here names the table {table}, which {' and '.join(sorted(makers[table] - {path}))} makes"
        for path, texts in words.items()
        for line, text in texts
        for table in NAMED.findall(text)
        if makers.get(table, set()) - {path}
    }
    print("\n".join(sorted(breaches)))
    sys.exit(1 if breaches else 0)
