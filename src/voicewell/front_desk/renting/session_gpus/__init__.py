"""Session GPUs: Renting's one port to its sessions' GPUs, with its adapter and fake beside it. The Mac's adapter sits
in the Mac's startup, since it builds the session's program, which Renting may not load."""

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Protocol

from voicewell.front_desk.renting.runpod import Card
from voicewell.shared.front_desk_asks import FrontDeskAsk

if TYPE_CHECKING:
    from _typeshed import DataclassInstance


@dataclass(frozen=True)
class SessionGpuSettings:
    """The settings a session's GPU runs its Session app with, each set as the variable of its name in capitals, such as
    SHARED_SECRET. Its keys reach it only on the GPU."""

    # This session's Shared secret, which every Front desk ask it answers carries, as does each ask it makes of the
    # Front desk.
    shared_secret: str
    # Where the session reaches the Front desk, such as https://voicewell.stream, for its Group's Enrolled voices.
    front_desk_address: str
    # The Anthropic key, which translates the session's Bubbles.
    anthropic_api_key: str
    # The Hugging Face token the models are downloaded with, under the name its library reads.
    hf_token: str
    # When RunPod stops the session's GPU, which the session ends itself shortly before.
    stop_at: datetime
    # The name of the Group the session is held for, which it tells every Phone.
    group_name: str


# Where, at the Front desk, a session's GPU fetches the code it runs, carrying its Shared secret as a Front desk ask does.
CODE_PATH = "/session-code"


class SessionGpus(Protocol):
    """Renting's port to its sessions' GPUs: a GPU rented for a session runs its Session app, holding the session's
    Shared secret, reached at the Session address its tunnel leads to, and is then made any Front desk ask carrying it
    there."""

    async def start(
        self, card: Card, shared_secret: str, tunnel_token: str, stop_at: datetime, group_name: str
    ) -> str | None:
        """A new GPU on `card`, or None if none is free, running the Group `group_name`'s Session app with `shared_secret`
        till it exits, reached via `tunnel_token`'s tunnel, stopped at `stop_at`; ready once it answers an ask."""
        ...

    async def ask[Answer: DataclassInstance](
        self, front_desk_ask: FrontDeskAsk[Answer], session_address: str, shared_secret: str
    ) -> Answer | None:
        """Makes `front_desk_ask` once, carrying `shared_secret`, of the session at `session_address`, and returns its
        answer, or None when no GPU gives one that reads as the ask's, such as while its session is still starting."""
        ...
