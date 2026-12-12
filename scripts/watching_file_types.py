"""Keeps the Watching page's types of the Watching file generated from its one definition, never edited by hand.
`write` regenerates them. `check` changes no file: it exits 1, printing what differs, when the types aren't exactly what
`write` would make, or when the sample Watching file couldn't have been written by the Bench or lacks a kind of Phone
message."""

import difflib
import sys
import typing
from pathlib import Path

from voicewell.bench.report.watching_file import read, typescript
from voicewell.phone_link.messages import ToPhone

ROOT = Path(__file__).resolve().parent.parent
GENERATED = ROOT / "src/voicewell/bench/watching/page/watching_file.ts"
SAMPLE = ROOT / "src/voicewell/bench/watching/page/sample.watching.json"
WRITE_COMMAND = "uv run python scripts/watching_file_types.py write"
HEADER = (
    f"// Generated from voicewell.bench.report.watching_file by `{WRITE_COMMAND}`.\n"
    "// Not edited by hand: scripts/check fails when this differs from the Watching file's definition.\n\n"
)


def kinds(message: typing.Any) -> set[str]:
    """The kind of every message `message` may be, through the type aliases that group them, such as a Phone's state."""
    if isinstance(message, typing.TypeAliasType):
        return kinds(message.__value__)
    if args := typing.get_args(message):
        return set().union(*map(kinds, args))
    return {message.kind}


if __name__ == "__main__":
    expected = HEADER + typescript()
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
                print(f"\n{name} differs from the Watching file's definition. Run {WRITE_COMMAND}")
                sys.exit(1)
            try:
                sample = read(SAMPLE.read_text())
            except ValueError as wrong:
                sys.exit(f"{SAMPLE.relative_to(ROOT)} is no Watching file the Bench could write: {wrong!r}")
            # Watching's tests show a Sent to Phone row for each message in the sample, so it holds every kind.
            sent = {got.message.kind for clip in sample.clips for phone in clip.phones for got in phone.received}
            every = kinds(ToPhone)
            if every - sent:
                sys.exit(f"{SAMPLE.relative_to(ROOT)} has no message of kind {', '.join(sorted(every - sent))}")
        case _:
            sys.exit("Usage: watching_file_types.py write | check")
