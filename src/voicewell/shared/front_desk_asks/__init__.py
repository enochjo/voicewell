"""The Front desk asks, each defined once for both ends: made at the Front desk's end, for Session GPUs' adapter, and
answered at the GPU end, in the session's own program, through the Session app's job its definition names. A new ask is
its definition, its place in FRONT_DESK_ASKS and the Session app's job for it. A session's report goes the other way,
through its port to the Front desk, whose adapter and fake sit beside it."""

import hmac
import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import TYPE_CHECKING, Any, Literal, Protocol

from starlette.routing import BaseRoute

from voicewell.shared.anthropic import TokensUsed
from voicewell.shared.phone_link import Ask, answering

if TYPE_CHECKING:
    import httpx2
    from _typeshed import DataclassInstance

__all__ = [
    "CREDITS_ASK",
    "SESSION_ENDED",
    "END_ASK",
    "HAIKU_USED_ASK",
    "HOST_PASS_ASK",
    "INVITE_ASK",
    "CreditsToldAnswer",
    "EndingAnswer",
    "FrontDeskAsk",
    "HaikuUsedAnswer",
    "HostPassAnswer",
    "InviteAnswer",
    "SessionReport",
    "SessionReports",
    "carries",
    "carrying",
    "credits_ask",
    "gpu_end",
]

log = logging.getLogger(__name__)

# The header every Front desk ask carries its Shared secret in.
SHARED_SECRET_HEADER = "Authorization"
# How long either end is given to answer one ask, in seconds, before it counts as no answer. An unmeasured starting
# value.
ANSWER_SECONDS = 10
# What Cloudflare answers for a session whose GPU hasn't opened its tunnel, or whose program isn't up behind it yet
# (developers.cloudflare.com/support/troubleshooting/http-status-codes).
NOT_UP = {530, 502}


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

    async def credits_are(self, *, low: bool) -> None:
        """Holds whether the Host's Credits are `low` from now on, telling each Host's Phone when that changes."""
        ...

    def haiku_used(self) -> TokensUsed:
        """Every token Anthropic has charged the session for so far, of Haiku's answers."""
        ...


@dataclass(frozen=True)
class _SecretAsk[Jobs, Answer: DataclassInstance](Ask[Jobs, Answer]):
    """One ask between the Front desk and a session's GPU, carrying that GPU's Shared secret and what it `tells` the end
    asked, if anything."""

    # Each thing it tells the end asked, by the header that carries it.
    tells: tuple[tuple[str, str], ...] = ()

    async def make(self, address: str, shared_secret: str, transport: "httpx2.AsyncBaseTransport") -> Answer | None:
        """Makes this ask once, carrying `shared_secret`, of the program at `address` over `transport`, which it closes.
        Returns None when no answer reads as this ask's; a refused or unreadable answer is recorded."""
        # Loaded only by a program that makes asks, as the rest here is loaded without a web client.
        import httpx2

        try:
            async with httpx2.AsyncClient(base_url=address, transport=transport, timeout=ANSWER_SECONDS) as client:
                response = await client.request(
                    self.method, self.path, headers=carrying(shared_secret) | dict(self.tells)
                )
        except httpx2.TransportError:
            # A GPU that is still starting can't be reached yet, nor a Front desk restarting.
            return None
        if response.status_code in NOT_UP:
            return None
        try:
            return self.read(response.raise_for_status().text)
        except (httpx2.HTTPStatusError, ValueError) as unreadable:
            # A refused or unreadable answer is recorded and counts as no answer.
            log.warning("No answer to %s %s: %s", self.method, self.path, unreadable)
            return None


@dataclass(frozen=True)
class FrontDeskAsk[Answer: DataclassInstance](_SecretAsk[SessionJobs, Answer]):
    """One Front desk ask, asked of a session's GPU. FRONT_DESK_ASKS lists every ask the GPU end answers."""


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
class CreditsToldAnswer:
    """The answer to the Credits ask: that the session holds what it was told."""

    kind: Literal["credits_told"] = "credits_told"


# The header the Credits ask carries whether they are low in, and what it says when they are.
CREDITS_LOW_HEADER = "Credits-Low"
LOW = "yes"


async def _credits_are(jobs: SessionJobs, headers: Mapping[str, str]) -> CreditsToldAnswer:
    await jobs.credits_are(low=headers[CREDITS_LOW_HEADER] == LOW)
    return CreditsToldAnswer()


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

# The ask to end the session, made when its Host's Credits can't cover its next minute, by its
# Host or by the owner.
END_ASK = FrontDeskAsk("/front-desk/end", _end)

# The ask that tells the session whether its Host's Credits are low, made each minute as credits_ask gives it.
CREDITS_ASK = FrontDeskAsk("/front-desk/credits", _credits_are)

# The ask for the tokens Haiku was charged for so far, made each minute to charge the Host for them.
HAIKU_USED_ASK = FrontDeskAsk("/front-desk/haiku-used", _report_haiku_used)

# Every Front desk ask, in the order defined, each answered by the GPU end.
FRONT_DESK_ASKS: tuple[FrontDeskAsk[Any], ...] = (
    HOST_PASS_ASK,
    INVITE_ASK,
    END_ASK,
    CREDITS_ASK,
    HAIKU_USED_ASK,
)


def gpu_end(shared_secret: str, jobs: SessionJobs) -> list[BaseRoute]:
    """The GPU end of every Front desk ask, as routes of the session's web interface. An ask carrying `shared_secret`
    gets its job's answer from `jobs`; one carrying any other secret, or none, is refused and reaches no job."""
    return answering(FRONT_DESK_ASKS, jobs, lambda request: carries(shared_secret, request.headers))


def credits_ask(*, low: bool) -> FrontDeskAsk[CreditsToldAnswer]:
    """The Credits ask, telling the session whether its Host's Credits are `low`."""
    return replace(CREDITS_ASK, tells=((CREDITS_LOW_HEADER, LOW if low else "no"),))


@dataclass(frozen=True)
class SessionReport:
    """What a session reports as it ends: every token Anthropic charged it for, and how long `ago` it ended. The two ends'
    clocks may differ, so it gives no moment."""

    haiku_used: TokensUsed
    ago: timedelta

    def as_an_ask(self) -> _SecretAsk["BillJobs", "BillClosedAnswer"]:
        """The ask that tells the Front desk this."""
        return replace(
            SESSION_ENDED,
            tells=(
                (INPUT_TOKENS_HEADER, str(self.haiku_used.input_tokens)),
                (OUTPUT_TOKENS_HEADER, str(self.haiku_used.output_tokens)),
                (ENDED_AGO_HEADER, str(self.ago.total_seconds())),
            ),
        )


class SessionReports(Protocol):
    """An ended session's port to the Front desk, carrying its Shared secret."""

    async def report(self, made: SessionReport) -> bool:
        """Reports `made` once, and says whether the Front desk answered that its bill is closed. Made again, it changes
        nothing."""
        ...


class BillJobs(Protocol):
    """The Front desk's job for the session's report."""

    async def session_ended(self, headers: Mapping[str, str], report: SessionReport) -> None:
        """Closes the bill of the session whose Shared secret `headers` carry, as `report` says. A report made again
        changes nothing."""
        ...


@dataclass(frozen=True)
class BillClosedAnswer:
    """The answer to the session's report: that its bill is closed."""

    kind: Literal["bill_closed"] = "bill_closed"


# The headers of the session's report: its tokens read and written, and how many seconds ago it ended.
INPUT_TOKENS_HEADER = "Haiku-Input-Tokens"
OUTPUT_TOKENS_HEADER = "Haiku-Output-Tokens"
ENDED_AGO_HEADER = "Ended-Seconds-Ago"


async def _session_ended(jobs: BillJobs, headers: Mapping[str, str]) -> BillClosedAnswer:
    used = TokensUsed(int(headers[INPUT_TOKENS_HEADER]), int(headers[OUTPUT_TOKENS_HEADER]))
    ago = timedelta(seconds=float(headers[ENDED_AGO_HEADER]))
    await jobs.session_ended(headers, SessionReport(used, ago))
    return BillClosedAnswer()


# The ask a session makes of the Front desk once it has ended, as its report gives it.
SESSION_ENDED = _SecretAsk("/session-ended", _session_ended)
