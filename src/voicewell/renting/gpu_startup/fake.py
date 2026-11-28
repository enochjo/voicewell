"""The one fake of the Front desk's port to its sessions' GPUs, for tests (ADR 39, 42)."""

from typing import TYPE_CHECKING, Any

from voicewell.renting.gpu_startup import FrontDeskAsk
from voicewell.renting.runpod.fake import FakeRunPod

if TYPE_CHECKING:
    from _typeshed import DataclassInstance


class FakeSessionGpus:
    """Sessions' GPUs reached at `session_address`, answering from a short script written with `answer`: every GPU
    running on `runpod` answers each ask scripted, at once and every time. An ask never scripted is never answered,
    as by a GPU whose start failed.

    A GPU not running on `runpod`, never rented or already ended, never answers.
    """

    def __init__(self, runpod: FakeRunPod, session_address: str) -> None:
        self._runpod = runpod
        self.session_address = session_address
        self._script: dict[FrontDeskAsk[Any], Any] = {}

    def answer[Answer: DataclassInstance](self, front_desk_ask: FrontDeskAsk[Answer], answer: Answer) -> None:
        """From now on, every running GPU answers `front_desk_ask` with `answer`, which must be an answer to it."""
        self._script[front_desk_ask] = answer

    async def ask[Answer: DataclassInstance](self, front_desk_ask: FrontDeskAsk[Answer], gpu: str) -> Answer | None:
        if gpu not in self._runpod.running:
            return None
        # `answer` holds each scripted answer to the type of its own ask's answer.
        answer: Answer | None = self._script.get(front_desk_ask)
        return answer
