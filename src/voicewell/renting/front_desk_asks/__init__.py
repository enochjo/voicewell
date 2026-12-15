"""The Front desk asks, each defined once for both ends: made at the Front desk's end, for Session GPUs' adapter, and
answered at the GPU end, in `gpu_end`, in the session's own program, through the Session app's job its definition names.
A new ask is its definition, its place in FRONT_DESK_ASKS and the Session app's job for it, and nothing else."""

import hmac
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Protocol

from voicewell.phone_link import Ask

if TYPE_CHECKING:
    import httpx2
    from _typeshed import DataclassInstance

__all__ = ["HOST_PASS_ASK", "INVITE_ASK", "FrontDeskAsk", "HostPassAnswer", "InviteAnswer", "carries"]

log = logging.getLogger(__name__)

# The header every Front desk ask carries its Shared secret in.
SHARED_SECRET_HEADER = "Authorization"
# How long a session is given to answer one ask, in seconds, before it counts as no answer. An unmeasured starting
# value.
ANSWER_SECONDS = 10


class SessionJobs(Protocol):
    """The jobs the Session app offers for the Front desk asks, one per ask, handed to the GPU end by the program's
    startup. The Session app knows neither the asks nor the Shared secret."""

    async def give_host_pass(self) -> str:
        """A fresh Host pass, which works once."""
        ...

    async def give_invite(self) -> str:
        """The session's invite, which lets any Phone in as a Guest's."""
        ...


@dataclass(frozen=True)
class FrontDeskAsk[Answer: DataclassInstance](Ask[SessionJobs, Answer]):
    """One Front desk ask: where on a session's GPU it is asked, and the answer it gets, made carrying the Shared secret
    of the GPU asked. Building one registers it nowhere; FRONT_DESK_ASKS lists every ask the GPU end answers."""

    async def make(
        self, session_address: str, shared_secret: str, transport: "httpx2.AsyncBaseTransport"
    ) -> Answer | None:
        """Makes this ask once, carrying `shared_secret`, of the session at `session_address` over `transport`, which it
        closes. Returns None when no answer reads as this ask's; a refused or unreadable answer is recorded."""
        # Only the Front desk makes asks, so only its program has a web client to make them with (pyproject's groups).
        import httpx2

        try:
            async with httpx2.AsyncClient(
                base_url=session_address, transport=transport, timeout=ANSWER_SECONDS
            ) as client:
                response = await client.request(self.method, self.path, headers=_headers(shared_secret))
        except httpx2.TransportError:
            # A GPU that is still starting can't be reached yet.
            return None
        try:
            return self.read(response.raise_for_status().text)
        except (httpx2.HTTPStatusError, ValueError) as unreadable:
            # A refused or unreadable answer is recorded and counts as no answer.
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


async def _give_host_pass(jobs: SessionJobs, headers: Mapping[str, str]) -> HostPassAnswer:
    return HostPassAnswer(await jobs.give_host_pass())


@dataclass(frozen=True)
class InviteAnswer:
    """The answer to the invite ask: the session's invite, which lets any Phone in as a Guest's."""

    invite: str
    kind: Literal["invite"] = "invite"


async def _give_invite(jobs: SessionJobs, headers: Mapping[str, str]) -> InviteAnswer:
    return InviteAnswer(await jobs.give_invite())


# The ask for a Host pass, to send the Host's Phone into the session.
HOST_PASS_ASK = FrontDeskAsk("/front-desk/host-pass", _give_host_pass)

# The ask for the session's invite, to send a Guest's Phone in. The first answer to it shows the session is ready.
INVITE_ASK = FrontDeskAsk("/front-desk/invite", _give_invite)

# Every Front desk ask, in the order defined, each answered by the GPU end.
FRONT_DESK_ASKS: tuple[FrontDeskAsk[Any], ...] = (HOST_PASS_ASK, INVITE_ASK)
