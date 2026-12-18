"""Session GPUs: Renting's one port to its sessions' GPUs, with its adapter and fake beside it. The Mac's adapter sits
in the Mac's startup, since it builds the session's program, which Renting may not load."""

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Protocol

from voicewell.renting.card import Card
from voicewell.renting.front_desk_asks import FrontDeskAsk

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
    # When RunPod stops the session's GPU, which the session ends itself shortly before.
    stop_at: datetime


# Where, at the Front desk, a session's GPU fetches the code it runs, carrying its Shared secret as a Front desk ask does.
CODE_PATH = "/session-code"


class SessionGpus(Protocol):
    """Renting's port to its sessions' GPUs: a GPU rented for a session runs its Session app, holding the session's
    Shared secret, reached at the Session address its tunnel leads to, and is then made any Front desk ask carrying it
    there."""

    async def start(self, card: Card, shared_secret: str, tunnel_token: str, stop_at: datetime) -> str | None:
        """A new GPU on `card`, or None if none is free, running the Session app with `shared_secret` until it exits,
        reached through the tunnel `tunnel_token` opens, stopped at `stop_at`; ready once it answers an ask."""
        ...

    async def ask[Answer: DataclassInstance](
        self, front_desk_ask: FrontDeskAsk[Answer], session_address: str, shared_secret: str
    ) -> Answer | None:
        """Makes `front_desk_ask` once, carrying `shared_secret`, of the session at `session_address`, and returns its
        answer, or None when no GPU gives one that reads as the ask's, such as while its session is still starting."""
        ...
