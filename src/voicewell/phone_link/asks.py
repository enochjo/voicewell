"""The Ask mechanism, which every ask over the web is built by, a Phone page ask and a Front desk ask alike, and both
ends of every ask the Front desk answers: each Phone page ask and the deploy gate, with every answer each may get
(ADR 111)."""

import hmac
import typing
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Any, Literal, Protocol, TypeAliasType

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import BaseRoute, Route

from voicewell.phone_link.reading_rule import as_sent, read_exactly


@dataclass(frozen=True)
class Ask[Jobs, Answer]:
    """The one mechanism every ask over the web is built by, a Phone page ask and a Front desk ask alike (ADR 111):
    where it is asked, and the job that answers it, whose answers are every answer the ask may get, each named by its
    kind. It reads an answer exactly, as every message is read, writes one, and is answered at its place by `answering`.

    Building an ask registers it nowhere: each kind of ask lists its asks itself, after their definitions.
    """

    # Where the ask is made, under the asked program's address.
    path: str
    # Answers the ask from the jobs handed to its end, the job named for the ask among them. It answers with one
    # dataclass, or a type alias of a union of them, each of fields and a `kind` naming it, sent as one JSON object with
    # the same field names.
    answered_by: Callable[[Jobs], Awaitable[Answer]]

    @property
    def method(self) -> Literal["POST"]:
        """How every ask is made."""
        return "POST"

    @property
    def name(self) -> str:
        """The ask's name, the name of what answers it without the underscore it is kept private by."""
        return self.answered_by.__name__.removeprefix("_")

    @property
    def answers(self) -> TypeAliasType | type:
        """Every answer the ask may get, as its job declares them."""
        answers = typing.get_type_hints(self.answered_by)["return"]
        assert isinstance(answers, TypeAliasType | type), f"{self.name} doesn't answer with a dataclass or type alias"
        return answers

    def read(self, text: str) -> Answer:
        """The answer in `text`, as received. Raises ValueError when `text` isn't exactly one of the answers."""
        answer = read_exactly(text, self.answers)
        if answer is None:
            raise ValueError(f"not an answer to {self.method} {self.path}: {text!r}")
        return typing.cast(Answer, answer)


# The status an ask that isn't let in is answered with.
NOT_LET_IN_STATUS = 401


def answering[Jobs](asks: Iterable[Ask[Jobs, Any]], jobs: Jobs, let_in: Callable[[Request], bool]) -> list[BaseRoute]:
    """The routes that answer each of `asks` at the place its definition gives, through its definition from `jobs`,
    with its answer sent as every message is. An ask `let_in` refuses is answered with a refusal and no answer, and
    reaches no job.
    """

    def route(ask: Ask[Jobs, Any]) -> BaseRoute:
        async def answer(request: Request) -> Response:
            if not let_in(request):
                return Response(status_code=NOT_LET_IN_STATUS)
            return JSONResponse(as_sent(await ask.answered_by(jobs)))

        return Route(ask.path, answer, methods=[ask.method])

    return [route(ask) for ask in asks]


@dataclass(frozen=True)
class WayIn:
    """What sends the Host's Phone into a session: where it connects, the Session address, and the Host pass it
    arrives with."""

    session_address: str
    host_pass: str
    kind: Literal["way_in"] = "way_in"


@dataclass(frozen=True)
class StartFailed:
    """That a session couldn't start, with `why` in words for the Host. No GPU was left running."""

    why: str
    kind: Literal["start_failed"] = "start_failed"


# Every answer to starting a session: the Host's way in, or that it couldn't start.
type SessionStart = WayIn | StartFailed


@dataclass(frozen=True)
class SessionLiveOrStarting:
    """That a session is live or starting, so deploying the Front desk now would cut it off."""

    kind: Literal["session_live_or_starting"] = "session_live_or_starting"


@dataclass(frozen=True)
class NoSessionLiveOrStarting:
    """That no session is live or starting, so the Front desk can be deployed now."""

    kind: Literal["no_session_live_or_starting"] = "no_session_live_or_starting"


# Every answer to the deploy gate: a session is live or starting, or none is (ADR 110).
type DeployGateAnswer = SessionLiveOrStarting | NoSessionLiveOrStarting


class FrontDeskJobs(Protocol):
    """The jobs that answer the asks the Front desk answers, handed to the Phone link by the Front desk's startup.
    Each is named by its ask's definition."""

    async def start_session(self) -> SessionStart:
        """Starts a session and answers with the Host's way in, or that it couldn't start."""
        ...

    async def any_session_live_or_starting(self) -> bool:
        """Whether any session is live or starting, from the moment its GPU is rented until that GPU is ended."""
        ...


# One Phone page ask: where on the Front desk it is asked and the job of the Front desk's that answers it, as
# FrontDeskJobs declares it, whose answers are every answer the ask may get, each named by its kind (ADR 111).
type PhonePageAsk[Answer] = Ask[FrontDeskJobs, Answer]


async def _start_session(jobs: FrontDeskJobs) -> SessionStart:
    return await jobs.start_session()


# Starting a session, for the Host's Phone: answered with the Host's way in, or that the session couldn't start.
START_SESSION: PhonePageAsk[SessionStart] = Ask("/sessions", _start_session)

# Every Phone page ask, in the order defined, each answered by the Front desk and carried by the browser half (ADR 111).
PHONE_PAGE_ASKS: tuple[PhonePageAsk[Any], ...] = (START_SESSION,)


async def _whether_any_session_is_live_or_starting(jobs: FrontDeskJobs) -> DeployGateAnswer:
    return SessionLiveOrStarting() if await jobs.any_session_live_or_starting() else NoSessionLiveOrStarting()


# The deploy gate: whether any session is live or starting, asked by a merge before it deploys the Front desk (ADR 110).
# The Phone page never makes it, so the browser half doesn't carry it (ADR 111).
DEPLOY_GATE: Ask[FrontDeskJobs, DeployGateAnswer] = Ask("/deploy-gate", _whether_any_session_is_live_or_starting)


# The header a Phone page ask, such as starting a session, carries the Owner pass in.
OWNER_PASS_HEADER = "Owner-Pass"


def _anyone(request: Request) -> bool:
    # The deploy gate is asked from GitHub, which holds no Owner pass.
    return True


def answering_at_the_front_desk(jobs: FrontDeskJobs, owner_pass: str) -> list[BaseRoute]:
    """The routes of the Front desk's web interface where it is asked, one per Phone page ask and one for the deploy
    gate, each at the place its definition gives, answered through the job of `jobs` its definition names, with its
    answer named by its kind.

    Until sign-in exists, a Phone page ask is let in only when it carries `owner_pass`, the Owner pass, in
    OWNER_PASS_HEADER; the deploy gate lets everyone in.
    """

    def carries_the_owner_pass(request: Request) -> bool:
        # Compared in constant time, as the Shared secret is, so it can't be guessed a character at a time.
        return hmac.compare_digest(request.headers.get(OWNER_PASS_HEADER, "").encode(), owner_pass.encode())

    return [
        *answering(PHONE_PAGE_ASKS, jobs, carries_the_owner_pass),
        *answering((DEPLOY_GATE,), jobs, _anyone),
    ]
