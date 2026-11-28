"""The one fake of the Front desk's port to a session's GPU, for tests (ADR 42)."""

from voicewell.renting.gpu_startup import WayIn
from voicewell.renting.runpod.fake import FakeRunPod


class FakeSessionGpus:
    """Sessions' GPUs that answer from a one-line script: every GPU running on `runpod` answers the Host pass ask
    with `answers_with`, at once and every time; with None, no GPU ever answers, as one whose start failed.

    A GPU not running on `runpod`, never rented or already ended, never answers.
    """

    def __init__(self, runpod: FakeRunPod, answers_with: WayIn | None) -> None:
        self._runpod = runpod
        self._answers_with = answers_with

    async def ask_host_pass(self, gpu: str) -> WayIn | None:
        return self._answers_with if gpu in self._runpod.running else None
