"""The Front desk asks, each defined once for both ends (ADR 79), and the Front desk's port to a session's GPU.

Each ask is built by the one mechanism of every ask (ADR 80), and its definition makes it at the Front desk's end.
The port's adapter makes the asks of the sessions' GPUs through it; its fake answers them from a short script (ADR 39).
The GPU end, in `gpu_end`, answers every ask in FRONT_DESK_ASKS in the session's own program, each through the Session
app's job its definition names. A new ask is its definition, its place in FRONT_DESK_ASKS and the Session app's job for
it, and nothing else.
"""

import hmac
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Protocol

from voicewell.phone_link import Ask

if TYPE_CHECKING:
    import httpx2
    from _typeshed import DataclassInstance

log = logging.getLogger(__name__)

# The header every Front desk ask carries its Shared secret in (ADR 42).
SHARED_SECRET_HEADER = "Authorization"


class SessionJobs(Protocol):
    """The jobs the Session app offers for the Front desk asks, one per ask, handed to the GPU end by the program's
    startup. The Session app knows neither the asks nor the Shared secret (ADR 42)."""

    async def give_host_pass(self) -> str:
        """A fresh Host pass, which works once."""
        ...


@dataclass(frozen=True)
class FrontDeskAsk[Answer: DataclassInstance](Ask[SessionJobs, Answer]):
    """One Front desk ask: where on a session's GPU it is asked, and the answer it gets, built by the one mechanism of
    every ask (ADR 80) and made carrying the Shared secret of the GPU asked.

    Building one registers it nowhere; FRONT_DESK_ASKS lists every ask the GPU end answers.
    """

    async def make(
        self, session_address: str, shared_secret: str, transport: "httpx2.AsyncBaseTransport"
    ) -> Answer | None:
        """Makes this ask, once, carrying `shared_secret`, of the session at `session_address`, reached through
        `transport`, which carries this ask alone and is closed with it. Returns the answer as this definition reads it.

        Returns None when there is no answer that reads as this ask's: the session can't be reached, such as while
        its GPU is still starting; it refuses the ask or doesn't answer it with a success, as a session holding
        another Shared secret does; or its answer can't be read as this definition. The last two are recorded first.
        """
        # Only the Front desk makes asks, so only its program has a web client to make them with (pyproject's groups).
        import httpx2

        try:
            async with httpx2.AsyncClient(base_url=session_address, transport=transport, timeout=10) as client:
                response = await client.request(self.method, self.path, headers=_headers(shared_secret))
        except httpx2.TransportError:
            # A GPU that is still starting can't be reached yet.
            return None
        try:
            return self.read(response.raise_for_status().json())
        except (httpx2.HTTPStatusError, ValueError) as unreadable:
            # A refused or unreadable answer is recorded and counts as no answer (ADR 42).
            log.warning("No answer to %s %s: %s", self.method, self.path, unreadable)
            return None


def _headers(shared_secret: str) -> dict[str, str]:
    # The headers every ask is made with, carrying `shared_secret`, the asked GPU's Shared secret.
    return {SHARED_SECRET_HEADER: f"Bearer {shared_secret}"}


def carries(shared_secret: str, headers: Mapping[str, str]) -> bool:
    """Whether an ask that arrived with `headers` carries `shared_secret`, and no other secret or none."""
    carried = headers.get(SHARED_SECRET_HEADER, "")
    return hmac.compare_digest(carried.encode(), _headers(shared_secret)[SHARED_SECRET_HEADER].encode())


@dataclass(frozen=True)
class HostPassAnswer:
    """The answer to the Host pass ask: a fresh Host pass, which works once."""

    host_pass: str
    kind: Literal["host_pass"] = "host_pass"


async def _give_host_pass(jobs: SessionJobs) -> HostPassAnswer:
    return HostPassAnswer(await jobs.give_host_pass())


# The ask for a Host pass, to send the Host's Phone into the session.
HOST_PASS_ASK = FrontDeskAsk("/front-desk/host-pass", _give_host_pass)

# Every Front desk ask, in the order defined, each answered by the GPU end (ADR 42).
FRONT_DESK_ASKS: tuple[FrontDeskAsk[Any], ...] = (HOST_PASS_ASK,)


class SessionGpus(Protocol):
    """The Front desk's port to its sessions' GPUs: any Front desk ask, made of one GPU with its Shared secret.

    Every session's GPU is reached at the one Session address (ADR 27), and only the GPU named in an ask
    holds the Shared secret it carries, so no other GPU answers it. A new ask needs no change here.
    """

    # The Session address: where every session's GPU is reached, by Phones as by the Front desk asks.
    @property
    def session_address(self) -> str: ...

    async def ask[Answer: DataclassInstance](self, front_desk_ask: FrontDeskAsk[Answer], gpu: str) -> Answer | None:
        """Makes `front_desk_ask` of the session on the GPU named `gpu`, once, and returns its answer.

        Returns None when that GPU gives no answer that reads as the ask's, such as while it is still starting,
        or when another GPU answers at the Session address.
        """
        ...
