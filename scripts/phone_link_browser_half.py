"""Keeps the Phone page's copy of the Phone link's browser half generated from the Phone link, never edited by hand.
`write` regenerates it. `check` changes no file: it prints what differs and exits 1 when the copy isn't exactly what
`write` would make."""

import difflib
import sys
from pathlib import Path

from interface_marks import marked_public
from voicewell.phone_link.browser_half import browser_half

ROOT = Path(__file__).resolve().parent.parent
GENERATED = ROOT / "phone_page/page/src/phone_link.ts"
WRITE_COMMAND = "uv run python scripts/phone_link_browser_half.py write"
HEADER = (
    f"// Generated from voicewell.phone_link by `{WRITE_COMMAND}`. Not edited by hand:\n"
    "// scripts/check fails when this differs from what the Phone link generates.\n\n"
)


if __name__ == "__main__":
    expected = HEADER + marked_public(browser_half())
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
