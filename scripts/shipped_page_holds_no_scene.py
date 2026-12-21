"""The shipped page's check: fails, printing the chain of imports, when anything the shipped Phone page imports, however
indirectly, reaches the Scripted World or its Scenes, which are for checks and the try page only. Run by scripts/check."""

import re
import sys
from pathlib import Path

from project_settings import ROOT

PAGE = ROOT / "phone_page" / "src"
SHIPPED = PAGE / "main.tsx"
KEPT_OUT = {PAGE / "scripted_world.ts", PAGE / "scenes.ts", PAGE / "stepped_clock.ts"}
# Every import and export from another of the page's own files, with or without types only.
OWN_IMPORT = re.compile(r"""(?:\bfrom|\bimport|\bimport\()\s*['"](\.{1,2}/[^'"?]+)""")


def own_imports(module: Path) -> list[Path]:
    """The page's own script files `module` imports; styles and other files aren't scripts, so they import nothing."""
    found = []
    for target in OWN_IMPORT.findall(module.read_text()):
        reached = (module.parent / target).resolve()
        # As Vite resolves it: the file itself, with a script's ending added, written as .js, or a folder's index.
        bare = reached.with_suffix("") if reached.suffix in {".js", ".jsx"} else reached
        found += [
            file
            for file in (
                reached,
                *(bare.with_name(bare.name + ending) for ending in (".ts", ".tsx")),
                *(reached / f"index{ending}" for ending in (".ts", ".tsx")),
            )
            if file.suffix in {".ts", ".tsx"} and file.is_file()
        ]
    return found


def chains_to_kept_out() -> list[list[Path]]:
    """Each chain of imports from the shipped page to a module kept out of it, by the first way each module is reached."""
    reached_by = {SHIPPED: [SHIPPED]}
    waiting = [SHIPPED]
    while waiting:
        module = waiting.pop()
        for imported in own_imports(module):
            if imported not in reached_by:
                reached_by[imported] = [*reached_by[module], imported]
                waiting.append(imported)
    return [chain for module, chain in sorted(reached_by.items()) if module in KEPT_OUT]


def check_shipped_page() -> int:
    chains = chains_to_kept_out()
    for chain in chains:
        print(" imports ".join(module.relative_to(ROOT).as_posix() for module in chain))
    if chains:
        print("The shipped Phone page holds no Scripted World or Scene: only the try page imports them.")
    return 1 if chains else 0


if __name__ == "__main__":
    sys.exit(check_shipped_page())
