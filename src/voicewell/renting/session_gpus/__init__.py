"""Session GPUs: Renting's one port to its sessions' GPUs (ADR 131), with its fake beside it (ADR 150).

Session GPUs has no production adapter yet, and GPU startup is built as that adapter and nothing else (ADR 131).
The Mac's adapter sits in the Mac's startup, since it builds the session's program, which Renting may not load
(ADR 102).
"""

from typing import TYPE_CHECKING, Protocol

from voicewell.renting.front_desk_asks import FrontDeskAsk

if TYPE_CHECKING:
    from _typeshed import DataclassInstance


class SessionGpus(Protocol):
    """Renting's port to its sessions' GPUs: a GPU just rented for a session gets its Session app running, and is then
    made any Front desk ask, with its own Shared secret.

    Every session's GPU is reached at the one Session address (ADR 110), and only the GPU named in an ask holds the
    Shared secret it carries, so no other GPU answers it. A new ask needs no change here.
    """

    # The Session address: where every session's GPU is reached, by Phones as by the Front desk asks.
    @property
    def session_address(self) -> str: ...

    async def start(self, gpu: str) -> None:
        """Gets the Session app running on the GPU named `gpu`, just rented for a session, holding that GPU's Shared
        secret. Returns at once; the session is ready when it answers a Front desk ask."""
        ...

    async def ask[Answer: DataclassInstance](self, front_desk_ask: FrontDeskAsk[Answer], gpu: str) -> Answer | None:
        """Makes `front_desk_ask` of the session on the GPU named `gpu`, started by `start`, once, and returns its
        answer.

        Returns None when that GPU gives no answer that reads as the ask's, such as while it is still starting,
        or when another GPU answers at the Session address.
        """
        ...
