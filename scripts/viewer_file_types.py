"""Keeps the Viewer's types of the Viewer file, and the Errors' limits it colours by, generated from their one
definition. `write` regenerates them. `check` changes no file: it exits 1, printing what differs, when they aren't
exactly what `write` would make, when a sample of either benchmark, or of a run of several languages,
couldn't have been sent by the Viewer, or when the Diarization one lacks a kind of Phone message."""

import difflib
import sys
import typing
from pathlib import Path

from voicewell.benchmark.viewer.errors import LIMITS
from voicewell.benchmark.viewer_file import ViewerDiarizationRun, ViewerTranslationRun, read_viewer_file, typescript
from voicewell.phone_link.messages import ToPhone

ROOT = Path(__file__).resolve().parent.parent
GENERATED = ROOT / "src/voicewell/benchmark/viewer/page/viewer_file.ts"
SAMPLE = ROOT / "src/voicewell/benchmark/viewer/page/sample.viewer.json"
TRANSLATION_SAMPLE = ROOT / "src/voicewell/benchmark/viewer/page/sample.translation.viewer.json"
# A Translation run of three languages, each said and read in the other two.
LANGUAGES_SAMPLE = ROOT / "src/voicewell/benchmark/viewer/page/sample.languages.viewer.json"
WRITE_COMMAND = "uv run python scripts/viewer_file_types.py write"
HEADER = (
    f"// Generated from voicewell.benchmark.viewer_file by `{WRITE_COMMAND}`.\n"
    "// Not edited by hand: scripts/check fails when this differs from the Viewer file's definition.\n\n"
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
    expected = f"{HEADER}{typescript()}\n// The Errors' limits, as the Viewer marks Errors by them.\n{limits}"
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
                print(f"\n{name} differs from the Viewer file's definition. Run {WRITE_COMMAND}")
                sys.exit(1)
            try:
                sample = read_viewer_file(SAMPLE.read_text(), ViewerDiarizationRun)
                read_viewer_file(TRANSLATION_SAMPLE.read_text(), ViewerTranslationRun)
                read_viewer_file(LANGUAGES_SAMPLE.read_text(), ViewerTranslationRun)
            except ValueError as wrong:
                sys.exit(f"A sample is nothing the Viewer could send of its benchmark: {wrong!r}")
            # The Viewer's tests show a Sent to Phone row for each message in the sample, so it holds every kind.
            sent = {got.message.kind for clip in sample.after.clips for phone in clip.phones for got in phone.received}
            every = kinds(ToPhone)
            if every - sent:
                sys.exit(f"{SAMPLE.relative_to(ROOT)} has no message of kind {', '.join(sorted(every - sent))}")
        case _:
            sys.exit("Usage: viewer_file_types.py write | check")
