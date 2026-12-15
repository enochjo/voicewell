"""Keeps the Watching page's types of the Watching file, and the Flags' limits it colours by, generated from their one
definition. `write` regenerates them. `check` changes no file: it exits 1, printing what differs, when they aren't
exactly what `write` would make, when a sample of either route, or of a run of several languages, couldn't have been
sent by Watching, or when the Hearing one lacks a kind of Phone message."""

import difflib
import sys
import typing
from pathlib import Path

from voicewell.bench.watching.flags import LIMITS
from voicewell.bench.watching_file import WatchedHearingRun, WatchedTranslationRun, read_watching, typescript
from voicewell.phone_link.messages import ToPhone

ROOT = Path(__file__).resolve().parent.parent
GENERATED = ROOT / "src/voicewell/bench/watching/page/watching_file.ts"
SAMPLE = ROOT / "src/voicewell/bench/watching/page/sample.watching.json"
TRANSLATION_SAMPLE = ROOT / "src/voicewell/bench/watching/page/sample.translation.watching.json"
# A Translation run of three languages, each said and read in the other two.
LANGUAGES_SAMPLE = ROOT / "src/voicewell/bench/watching/page/sample.languages.watching.json"
WRITE_COMMAND = "uv run python scripts/watching_file_types.py write"
HEADER = (
    f"// Generated from voicewell.bench.watching_file by `{WRITE_COMMAND}`.\n"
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
    limits = "".join(f"export const {name} = {limit:g};\n" for name, limit in LIMITS.items())
    expected = f"{HEADER}{typescript()}\n// The Flags' limits, as Watching flags by them.\n{limits}"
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
                sample = read_watching(SAMPLE.read_text(), WatchedHearingRun)
                read_watching(TRANSLATION_SAMPLE.read_text(), WatchedTranslationRun)
                read_watching(LANGUAGES_SAMPLE.read_text(), WatchedTranslationRun)
            except ValueError as wrong:
                sys.exit(f"A sample is nothing Watching could send of its route: {wrong!r}")
            # Watching's tests show a Sent to Phone row for each message in the sample, so it holds every kind.
            sent = {got.message.kind for clip in sample.after.clips for phone in clip.phones for got in phone.received}
            every = kinds(ToPhone)
            if every - sent:
                sys.exit(f"{SAMPLE.relative_to(ROOT)} has no message of kind {', '.join(sorted(every - sent))}")
        case _:
            sys.exit("Usage: watching_file_types.py write | check")
