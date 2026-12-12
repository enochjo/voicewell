"""Session GPUs: Renting's one port to its sessions' GPUs, with its fake beside it. It has no production adapter yet.
The Mac's adapter sits in the Mac's startup, since it builds the session's program, which Renting may not load."""

from typing import TYPE_CHECKING, Protocol

from voicewell.renting.front_desk_asks import FrontDeskAsk

if TYPE_CHECKING:
    from _typeshed import DataclassInstance


class SessionGpus(Protocol):
    """Renting's port to its sessions' GPUs: a GPU just rented for a session gets its Session app running, and is then
    made any Front desk ask. Every session's GPU is reached at the one Session address, but only the GPU an ask names
    holds the Shared secret it carries, so no other GPU answers it."""

    # The Session address: where every session's GPU is reached, by Phones as by the Front desk asks.
    @property
    def session_address(self) -> str: ...

    async def start(self, gpu: str) -> None:
        """Gets the Session app running on the GPU named `gpu`, just rented for a session, holding that GPU's Shared
        secret. Returns at once; the session is ready when it answers a Front desk ask."""
        ...

    async def ask[Answer: DataclassInstance](self, front_desk_ask: FrontDeskAsk[Answer], gpu: str) -> Answer | None:
        """Makes `front_desk_ask` once of the session on the GPU named `gpu`, once started, and returns its answer, or
        None when that GPU gives none that reads as the ask's, such as while it is still starting."""
        ...
