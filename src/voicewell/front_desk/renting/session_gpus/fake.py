"""The fake of Session GPUs, for tests."""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from voicewell.front_desk.renting.cloudflare.fake import FakeCloudflare
from voicewell.front_desk.renting.runpod import SESSION, Card
from voicewell.front_desk.renting.runpod.fake import FakeRunPod
from voicewell.shared.front_desk_asks import CREDITS_ASK, END_ASK, FrontDeskAsk, credits_ask

if TYPE_CHECKING:
    from _typeshed import DataclassInstance


class FakeSessionGpus:
    """Sessions' GPUs rented on `runpod`, each starting at once and reached through its tunnel on `cloudflare`. A GPU still
    running answers each scripted ask that carries its Shared secret and is made at its tunnel's address, even while
    RunPod is unreachable. An ask never scripted is never answered, as by a GPU whose start failed."""

    def __init__(self, runpod: FakeRunPod, cloudflare: FakeCloudflare) -> None:
        self._runpod = runpod
        self.cloudflare = cloudflare
        # The Shared secret each GPU started holds, by the GPU's name.
        self.shared_secrets: dict[str, str] = {}
        # The name of the Group each GPU started holds its session for, by the GPU's name.
        self.group_names: dict[str, str] = {}
        # The token of the tunnel each GPU started dials out through, by the GPU's name.
        self._tunnel_tokens: dict[str, str] = {}
        # What answers each ask scripted, by the ask's path, whatever it tells.
        self._script: dict[str, Any] = {}
        # Whether each session was last told its Host's Credits are low, by its GPU's name.
        self.credits_low: dict[str, bool] = {}
        # The name of each GPU whose session was told to end.
        self.told_to_end: set[str] = set()

    def answer[Answer: DataclassInstance](self, front_desk_ask: FrontDeskAsk[Answer], answer: Answer) -> None:
        """From now on, every GPU started and still rented answers `front_desk_ask` with `answer`, which must be an
        answer to it."""
        self._script[front_desk_ask.path] = answer

    def stops_answering(self, front_desk_ask: FrontDeskAsk[Any]) -> None:
        """From now on, no GPU answers `front_desk_ask`, as when a session can't be reached for a while."""
        self._script.pop(front_desk_ask.path, None)

    async def start(
        self, card: Card, shared_secret: str, tunnel_token: str, stop_at: datetime, group_name: str
    ) -> str | None:
        gpu = await self._runpod.rent_to_run(card, SESSION, "session-gpu", {}, stop_at)
        if gpu is not None:
            self.shared_secrets[gpu] = shared_secret
            self.group_names[gpu] = group_name
            self._tunnel_tokens[gpu] = tunnel_token
        return gpu

    async def ask[Answer: DataclassInstance](
        self, front_desk_ask: FrontDeskAsk[Answer], session_address: str, shared_secret: str
    ) -> Answer | None:
        token = self.cloudflare.token_reached_at(session_address)
        reached = next(
            (
                gpu
                for gpu in self._runpod.running
                if self.shared_secrets.get(gpu) == shared_secret
                and self._tunnel_tokens.get(gpu) == token
                and not self._runpod.has_stopped(gpu)
            ),
            None,
        )
        if reached is None:
            return None
        # `answer` holds each scripted answer to the type of its own ask's answer.
        answer: Answer | None = self._script.get(front_desk_ask.path)
        if answer is not None and front_desk_ask.path == CREDITS_ASK.path:
            self.credits_low[reached] = front_desk_ask == credits_ask(low=True)
        if answer is not None and front_desk_ask.path == END_ASK.path:
            self.told_to_end.add(reached)
        return answer
