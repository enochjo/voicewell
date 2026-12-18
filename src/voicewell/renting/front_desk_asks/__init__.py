"""The Front desk asks, each defined once for both ends: made at the Front desk's end, for Session GPUs' adapter, and
answered at the GPU end, in `gpu_end`, in the session's own program, through the Session app's job its definition names.
A new ask is its definition, its place in FRONT_DESK_ASKS and the Session app's job for it, and nothing else."""

import hmac
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Protocol

from voicewell.anthropic import TokensUsed
from voicewell.phone_link import Ask

if TYPE_CHECKING:
    import httpx2
    from _typeshed import DataclassInstance

__all__ = [
    "CREDITS_LOW_ASK",
    "END_ASK",
    "HAIKU_USED_ASK",
    "HOST_PASS_ASK",
    "INVITE_ASK",
    "CreditsLowAnswer",
    "EndingAnswer",
    "FrontDeskAsk",
    "HaikuUsedAnswer",
    "HostPassAnswer",
    "InviteAnswer",
    "carries",
    "carrying",
]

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

    async def end(self) -> None:
        """Ends the session the way it ends shortly before RunPod stops its GPU."""
        ...

    async def warn_credits_low(self) -> None:
        """Tells the Host's Phone that its Credits cover only a few minutes more."""
        ...

    def haiku_used(self) -> TokensUsed:
        """Every token Anthropic has charged the session for so far, of Haiku's answers."""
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
                response = await client.request(self.method, self.path, headers=carrying(shared_secret))
        except httpx2.TransportError:
            # A GPU that is still starting can't be reached yet.
            return None
        try:
            return self.read(response.raise_for_status().text)
        except (httpx2.HTTPStatusError, ValueError) as unreadable:
            # A refused or unreadable answer is recorded and counts as no answer.
            log.warning("No answer to %s %s: %s", self.method, self.path, unreadable)
            return None


def carrying(shared_secret: str) -> dict[str, str]:
    """The headers an ask between the Front desk and a session's GPU is made with, carrying their `shared_secret`."""
    return {SHARED_SECRET_HEADER: f"Bearer {shared_secret}"}


def carries(shared_secret: str, headers: Mapping[str, str]) -> bool:
    """Whether an ask that arrived with `headers` carries `shared_secret`, and no other secret or none."""
    carried = headers.get(SHARED_SECRET_HEADER, "")
    return hmac.compare_digest(carried.encode(), carrying(shared_secret)[SHARED_SECRET_HEADER].encode())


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


@dataclass(frozen=True)
class EndingAnswer:
    """The answer to the end ask: that the session is ending."""

    kind: Literal["ending"] = "ending"


async def _end(jobs: SessionJobs, headers: Mapping[str, str]) -> EndingAnswer:
    await jobs.end()
    return EndingAnswer()


@dataclass(frozen=True)
class CreditsLowAnswer:
    """The answer to the Credits-low ask: that the Host's Phone is told."""

    kind: Literal["credits_low"] = "credits_low"


async def _warn_credits_low(jobs: SessionJobs, headers: Mapping[str, str]) -> CreditsLowAnswer:
    await jobs.warn_credits_low()
    return CreditsLowAnswer()


@dataclass(frozen=True)
class HaikuUsedAnswer:
    """The answer to the Haiku ask: every token Anthropic has charged the session for so far, read and written."""

    input_tokens: int
    output_tokens: int
    kind: Literal["haiku_used"] = "haiku_used"


async def _report_haiku_used(jobs: SessionJobs, headers: Mapping[str, str]) -> HaikuUsedAnswer:
    used = jobs.haiku_used()
    return HaikuUsedAnswer(used.input_tokens, used.output_tokens)


# The ask for a Host pass, to send the Host's Phone into the session.
HOST_PASS_ASK = FrontDeskAsk("/front-desk/host-pass", _give_host_pass)

# The ask for the session's invite, to send a Guest's Phone in. The first answer to it shows the session is ready.
INVITE_ASK = FrontDeskAsk("/front-desk/invite", _give_invite)

# The ask to end the session, made when its Host's Credits can't cover its next minute.
END_ASK = FrontDeskAsk("/front-desk/end", _end)

# The ask to warn the Host's Phone, made when its Credits cover 5 minutes or fewer.
CREDITS_LOW_ASK = FrontDeskAsk("/front-desk/credits-low", _warn_credits_low)

# The ask for the tokens Haiku was charged for so far, made each minute to charge the Host for them.
HAIKU_USED_ASK = FrontDeskAsk("/front-desk/haiku-used", _report_haiku_used)

# Every Front desk ask, in the order defined, each answered by the GPU end.
FRONT_DESK_ASKS: tuple[FrontDeskAsk[Any], ...] = (HOST_PASS_ASK, INVITE_ASK, END_ASK, CREDITS_LOW_ASK, HAIKU_USED_ASK)
