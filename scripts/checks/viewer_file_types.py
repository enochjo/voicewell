"""Keeps the Viewer's types of the Viewer file generated from its one definition: `write` or `check`. `check` also exits 1
when the sample couldn't have been sent by the Viewer, or lacks a kind of Phone message."""

import sys

from generated import ROOT, keep_generated, typescript_file

from voicewell.benchmark.viewer.browser_half import typescript
from voicewell.benchmark.viewer.sent import ViewerRun
from voicewell.benchmark.viewer_file import read_as
from voicewell.shared.phone_link.messages import ToPhone
from voicewell.shared.phone_link.reading_rule import kind_of, kinds_of

SAMPLE = ROOT / "src/voicewell/benchmark/viewer/page/sample.viewer.json"
DEFINED_BY = "the Viewer file's definition"


if __name__ == "__main__":
    keep_generated(
        ROOT / "src/voicewell/benchmark/viewer/page/viewer_file.ts",
        typescript_file(typescript(), "voicewell.benchmark.viewer.sent", DEFINED_BY),
        DEFINED_BY,
    )
    try:
        sample = read_as(ViewerRun, SAMPLE.read_text())
    except ValueError as wrong:
        sys.exit(f"The sample is nothing the Viewer could send: {wrong!r}")
    # The Viewer shows a Sent to Phone row for each message, so the sample holds every kind.
    sent = {got.message.kind for clip in sample.this_run.clips for phone in clip.phones for got in phone.received}
    every = {kind_of(message) for message in kinds_of(ToPhone)}
    if every - sent:
        sys.exit(f"{SAMPLE.relative_to(ROOT)} has no message of kind {', '.join(sorted(every - sent))}")
