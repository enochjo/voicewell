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

    # The permanent id of the Group the session is held for.
    group: str
    # This session's Shared secret, which every Front desk ask it answers carries.
    shared_secret: str
    # The Anthropic key, which translates the session's Bubbles.
    anthropic_api_key: str
    # The Home shelf's bucket, and the Session key, which reaches only its Groups' Remembered voices there.
    tigris_home_bucket: str
    tigris_session_key_id: str
    tigris_session_secret: str
    # When RunPod stops the session's GPU, which the session ends itself shortly before.
    stop_at: datetime


# Where, at the Front desk, a session's GPU fetches the code it runs, carrying its Shared secret as a Front desk ask does.
CODE_PATH = "/session-code"


class SessionGpus(Protocol):
    """Renting's port to its sessions' GPUs: a GPU rented for a session runs its Session app, holding the session's
    Shared secret, and is then made any Front desk ask carrying it. Every session's GPU is reached at the one Session
    address, but only the GPU holding the Shared secret an ask carries answers it."""

    # The Session address: where every session's GPU is reached, by Phones as by the Front desk asks.
    @property
    def session_address(self) -> str: ...

    async def start(self, card: Card, group: str, shared_secret: str, stop_at: datetime) -> str | None:
        """A new GPU on `card`, or None if none is free, running the Session app for the Group `group` with `shared_secret`
        until it exits, stopped by RunPod at `stop_at`. Ready once it answers a Front desk ask."""
        ...

    async def ask[Answer: DataclassInstance](
        self, front_desk_ask: FrontDeskAsk[Answer], shared_secret: str
    ) -> Answer | None:
        """Makes `front_desk_ask` once, carrying `shared_secret`, of the session holding it, and returns its answer, or
        None when no GPU gives one that reads as the ask's, such as while its session is still starting."""
        ...
