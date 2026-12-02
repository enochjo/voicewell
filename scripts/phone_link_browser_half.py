"""Keeps the Phone page's copy of the Phone link's browser half, phone_page/src/phone_link.ts, generated from the Phone
link's definitions and never edited by hand (ADR 111).

`write` regenerates the file. `check`, run by scripts/check, changes no file: it prints what differs and exits 1
when the file isn't exactly what `write` would make, whether a definition changed or the file was edited by hand.
"""

import difflib
import sys
from pathlib import Path

from voicewell.phone_link.browser_half import browser_half

ROOT = Path(__file__).resolve().parent.parent
GENERATED = ROOT / "phone_page/src/phone_link.ts"
WRITE_COMMAND = "uv run python scripts/phone_link_browser_half.py write"
HEADER = (
    f"// Generated from voicewell.phone_link by `{WRITE_COMMAND}`. Not edited by hand:\n"
    "// scripts/check fails when this differs from what the Phone link generates (ADR 111).\n\n"
)


if __name__ == "__main__":
    expected = HEADER + browser_half()
    match sys.argv[1:]:
        case ["write"]:
            GENERATED.write_text(expected)
        case ["check"]:
            kept = GENERATED.read_text()
            if kept != expected:
                name = str(GENERATED.relative_to(ROOT))
                sys.stdout.writelines(
                    difflib.unified_diff(kept.splitlines(True), expected.splitlines(True), name, "generated")
                )
                print(f"\n{name} differs from the Phone link's definitions. Run {WRITE_COMMAND}")
                sys.exit(1)
        case _:
            sys.exit("Usage: phone_link_browser_half.py write | check")
