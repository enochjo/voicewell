"""The settings check: fails, naming each place, when Voicewell's code looks into the environment itself. It may only
hand `os.environ` on whole, as to `read_settings`, which stops a program at once when a setting is missing."""

import ast
import sys

from checkout import ROOT, SEAM_TEST, kept_files

LOOKS_INSIDE = {"environ", "environb", "getenv", "getenvb"}


def looks_inside(path: str) -> list[str]:
    tree = ast.parse((ROOT / path).read_text(), filename=path)
    handed_on = {id(given) for node in ast.walk(tree) if isinstance(node, ast.Call) for given in node.args}
    breaches = []
    for node in ast.walk(tree):
        match node:
            case ast.Attribute(value=ast.Name(id="os"), attr=name) if name in LOOKS_INSIDE:
                if name != "environ" or id(node) not in handed_on:
                    breaches.append(f"{path}:{node.lineno}: os.{name} is looked into here")
            case ast.ImportFrom(module="os", names=names) if LOOKS_INSIDE & {alias.name for alias in names}:
                breaches.append(f"{path}:{node.lineno}: the environment is imported by name, which hides who reads it")
            case _:
                pass
    return breaches


if __name__ == "__main__":
    ours = [path for path in kept_files() if path.startswith("src/") and path.endswith(".py")]
    breaches = [breach for path in ours if not SEAM_TEST.search(path) for breach in looks_inside(path)]
    print("\n".join(breaches))
    sys.exit(1 if breaches else 0)
