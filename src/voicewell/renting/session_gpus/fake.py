"""The fake of Session GPUs, for tests."""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from voicewell.renting.card import Card
from voicewell.renting.front_desk_asks import FrontDeskAsk
from voicewell.renting.runpod import SESSION, RunPod

if TYPE_CHECKING:
    from _typeshed import DataclassInstance


class FakeSessionGpus:
    """Sessions' GPUs rented on `runpod` and reached at `session_address`, each starting at once. Every GPU started and
    still rented answers each scripted ask carrying its Shared secret at once, every time. An ask never scripted is never
    answered, as by a GPU whose start failed, and a GPU already ended never answers."""

    def __init__(self, runpod: RunPod, session_address: str) -> None:
        self._runpod = runpod
        self.session_address = session_address
        # The Shared secret each GPU started holds, by the GPU's name.
        self.shared_secrets: dict[str, str] = {}
        self._script: dict[FrontDeskAsk[Any], Any] = {}

    def answer[Answer: DataclassInstance](self, front_desk_ask: FrontDeskAsk[Answer], answer: Answer) -> None:
        """From now on, every GPU started and still rented answers `front_desk_ask` with `answer`, which must be an
        answer to it."""
        self._script[front_desk_ask] = answer

    async def start(self, card: Card, group: str, shared_secret: str, stop_at: datetime) -> str | None:
        gpu = await self._runpod.rent_to_run(card, SESSION, "session-gpu", {}, stop_at, lambda _request: None)
        if gpu is not None:
            self.shared_secrets[gpu] = shared_secret
        return gpu

    async def ask[Answer: DataclassInstance](
        self, front_desk_ask: FrontDeskAsk[Answer], shared_secret: str
    ) -> Answer | None:
        sessions = {rented.gpu for rented in await self._runpod.rented() if rented.rented_for == SESSION}
        if not any(self.shared_secrets.get(gpu) == shared_secret for gpu in sessions):
            return None
        # `answer` holds each scripted answer to the type of its own ask's answer.
        answer: Answer | None = self._script.get(front_desk_ask)
        return answer
