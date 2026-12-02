"""The Front desk's end of the Front desk asks (ADR 42): it makes them over the web."""

import hashlib
import hmac
from typing import TYPE_CHECKING

import httpx2

from voicewell.renting.front_desk_asks import FrontDeskAsk

if TYPE_CHECKING:
    from _typeshed import DataclassInstance


class FrontDeskEnd:
    """Keeps the SessionGpus promises by asking each session's GPU at `session_address`, over the web.

    Each GPU's Shared secret is derived from its name and `shared_secret_key`, so a restarted Front desk
    still holds every one (ADRs 28, 42).
    """

    def __init__(self, session_address: str, shared_secret_key: str) -> None:
        self.session_address = session_address
        self._shared_secret_key = shared_secret_key.encode()

    def shared_secret(self, gpu: str) -> str:
        """The Shared secret of the GPU named `gpu`: the one its session must hold to answer this end's asks."""
        return hmac.new(self._shared_secret_key, gpu.encode(), hashlib.sha256).hexdigest()

    async def ask[Answer: DataclassInstance](self, front_desk_ask: FrontDeskAsk[Answer], gpu: str) -> Answer | None:
        # A connection of its own per ask, so no ask depends on another or on the event loop of one before it.
        return await front_desk_ask.make(self.session_address, self.shared_secret(gpu), httpx2.AsyncHTTPTransport())
