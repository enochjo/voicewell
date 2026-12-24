"""Keeps what the Viewer's page knows of a run, its types and each kind of Error, generated from their definitions in Python:
`write` or `check`."""

from dataclasses import asdict

from generated import ROOT, keep_generated, typescript_file

from voicewell.benchmark.viewer.kinds import ERROR_KINDS
from voicewell.benchmark.viewer.served import ViewerRun
from voicewell.shared.wire import typescript

if __name__ == "__main__":
    kinds = {key: asdict(kind) for key, kind in ERROR_KINDS.items()}
    keep_generated(
        {
            ROOT / "src/voicewell/benchmark/viewer/page/viewer_file.ts": typescript_file(
                typescript({"errorKinds": kinds}, [ViewerRun]), "voicewell.benchmark.viewer"
            )
        }
    )
