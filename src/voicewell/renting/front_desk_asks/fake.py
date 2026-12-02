"""The fake of the Front desk's port to sessions' GPUs, for tests (ADRs 39, 42)."""

from typing import TYPE_CHECKING, Any

from voicewell.renting.front_desk_asks import FrontDeskAsk
from voicewell.renting.gpu_startup.fake import FakeGpuStartup
from voicewell.renting.runpod import RunPod

if TYPE_CHECKING:
    from _typeshed import DataclassInstance


class FakeSessionGpus:
    """Sessions' GPUs reached at `session_address`, answering from a short script written with `answer`: every GPU
    started by `gpu_startup` and still rented on `runpod` answers each ask scripted, at once and every time. An ask
    never scripted is never answered, as by a GPU whose start failed.

    A GPU never started, never rented or already ended, never answers.
    """

    def __init__(self, runpod: RunPod, gpu_startup: FakeGpuStartup, session_address: str) -> None:
        self._runpod = runpod
        self._gpu_startup = gpu_startup
        self.session_address = session_address
        self._script: dict[FrontDeskAsk[Any], Any] = {}

    def answer[Answer: DataclassInstance](self, front_desk_ask: FrontDeskAsk[Answer], answer: Answer) -> None:
        """From now on, every GPU started and still rented answers `front_desk_ask` with `answer`, which must be an answer to it."""
        self._script[front_desk_ask] = answer

    async def ask[Answer: DataclassInstance](self, front_desk_ask: FrontDeskAsk[Answer], gpu: str) -> Answer | None:
        if not self._gpu_startup.started(gpu) or gpu not in await self._runpod.rented():
            return None
        # `answer` holds each scripted answer to the type of its own ask's answer.
        answer: Answer | None = self._script.get(front_desk_ask)
        return answer
