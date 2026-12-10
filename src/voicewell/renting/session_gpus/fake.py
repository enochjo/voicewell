"""The fake of Session GPUs, for tests (ADRs 150, 131)."""

from typing import TYPE_CHECKING, Any

from voicewell.renting.front_desk_asks import FrontDeskAsk
from voicewell.renting.runpod import SESSION, RunPod

if TYPE_CHECKING:
    from _typeshed import DataclassInstance


class FakeSessionGpus:
    """Sessions' GPUs reached at `session_address`, starting every GPU at once and answering from a short script
    written with `answer`: every GPU started and still rented on `runpod` answers each ask scripted, at once and every
    time. An ask never scripted is never answered, as by a GPU whose start failed.

    A GPU never started, never rented or already ended, never answers.
    """

    def __init__(self, runpod: RunPod, session_address: str) -> None:
        self._runpod = runpod
        self.session_address = session_address
        self._started: set[str] = set()
        self._script: dict[FrontDeskAsk[Any], Any] = {}

    def answer[Answer: DataclassInstance](self, front_desk_ask: FrontDeskAsk[Answer], answer: Answer) -> None:
        """From now on, every GPU started and still rented answers `front_desk_ask` with `answer`, which must be an answer to it."""
        self._script[front_desk_ask] = answer

    async def start(self, gpu: str) -> None:
        self._started.add(gpu)

    async def ask[Answer: DataclassInstance](self, front_desk_ask: FrontDeskAsk[Answer], gpu: str) -> Answer | None:
        sessions = {rented.gpu for rented in await self._runpod.rented() if rented.rented_for == SESSION}
        if gpu not in self._started or gpu not in sessions:
            return None
        # `answer` holds each scripted answer to the type of its own ask's answer.
        answer: Answer | None = self._script.get(front_desk_ask)
        return answer
