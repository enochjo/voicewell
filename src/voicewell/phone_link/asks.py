"""Both ends of every ask the Front desk answers, each Phone page ask and the deploy gate, with every answer each may
get."""

import hmac
import typing
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol, TypeAliasType

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import BaseRoute, Route

from voicewell.phone_link.reading_rule import as_sent, read_exactly


@dataclass(frozen=True)
class Ask[Jobs, Answer]:
    """One ask over the web, a Phone page ask or a Front desk ask: where it is asked and the job that answers it. Its
    answers are every answer that job may give, each named by its kind. Building an ask registers it nowhere."""

    # Where the ask is made, under the asked program's address.
    path: str
    # Answers the ask, given the headers it arrived with, from the jobs handed to its end, with one of its answers.
    answered_by: Callable[[Jobs, Mapping[str, str]], Awaitable[Answer]]

    @property
    def method(self) -> Literal["POST"]:
        """How every ask is made."""
        return "POST"

    @property
    def name(self) -> str:
        """The ask's name, taken from the job that answers it."""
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
    """The routes that answer each of `asks` at its own place, from `jobs`. An ask `let_in` refuses gets a refusal and
    no answer, and reaches no job."""

    def route(ask: Ask[Jobs, Any]) -> BaseRoute:
        async def answer(request: Request) -> Response:
            if not let_in(request):
                return Response(status_code=NOT_LET_IN_STATUS)
            return JSONResponse(as_sent(await ask.answered_by(jobs, request.headers)))

        return Route(ask.path, answer, methods=[ask.method])

    return [route(ask) for ask in asks]


@dataclass(frozen=True)
class Starting:
    """That the session is starting or live, with the `mark` the Phone keeps to follow its start and get in: the Host
    mark on the Phone that started it, and on any other a mark that lets it in as a Guest."""

    mark: str
    kind: Literal["starting"] = "starting"


# Every answer to starting a session.
type SessionStart = Starting


@dataclass(frozen=True)
class GettingAGpu:
    """That the session's GPU isn't running yet."""

    kind: Literal["getting_a_gpu"] = "getting_a_gpu"


@dataclass(frozen=True)
class SettingUp:
    """That the session's GPU is running, and the session on it isn't ready yet."""

    kind: Literal["setting_up"] = "setting_up"


@dataclass(frozen=True)
class WayIn:
    """What sends the Host's Phone into its session: where it connects, the Session address, and the Host pass it
    arrives with, which works once."""

    session_address: str
    host_pass: str
    kind: Literal["way_in"] = "way_in"


@dataclass(frozen=True)
class GuestWayIn:
    """What sends a Guest's Phone into the session: where it connects, the Session address, and the session's invite
    it arrives with."""

    session_address: str
    invite: str
    kind: Literal["guest_way_in"] = "guest_way_in"


@dataclass(frozen=True)
class StartFailed:
    """That a session couldn't start, with `why` in words for the Host. No GPU was left running."""

    why: str
    kind: Literal["start_failed"] = "start_failed"


@dataclass(frozen=True)
class SessionGone:
    """That the mark asked with is for no session starting or live now, as once its session has ended."""

    kind: Literal["session_gone"] = "session_gone"


# Every answer to how a start is going: on its way, the Phone's way in once ready, or that it won't be.
type StartProgress = GettingAGpu | SettingUp | WayIn | GuestWayIn | StartFailed | SessionGone


@dataclass(frozen=True)
class SessionLiveOrStarting:
    """That a session is live or starting, so deploying the Front desk now would cut it off."""

    kind: Literal["session_live_or_starting"] = "session_live_or_starting"


@dataclass(frozen=True)
class NoSessionLiveOrStarting:
    """That no session is live or starting, so the Front desk can be deployed now."""

    kind: Literal["no_session_live_or_starting"] = "no_session_live_or_starting"


# Every answer to the deploy gate: a session is live or starting, or none is.
type DeployGateAnswer = SessionLiveOrStarting | NoSessionLiveOrStarting


class FrontDeskJobs(Protocol):
    """The jobs that answer the Front desk's asks, one per ask."""

    async def start_session(self) -> SessionStart:
        """Starts a session, or joins the one starting or live, and answers at once with the mark the Phone keeps."""
        ...

    async def start_progress(self, mark: str) -> StartProgress:
        """How the start of the session `mark` is for is going, or the Phone's way in once it is ready."""
        ...

    async def any_session_live_or_starting(self) -> bool:
        """Whether any session is live or starting, from the moment its GPU is rented until that GPU is ended."""
        ...


# One ask the Phone page makes of the Front desk.
type PhonePageAsk[Answer] = Ask[FrontDeskJobs, Answer]


# The header a Phone asking how its start is going carries its mark in.
MARK_HEADER = "Start-Mark"


async def _start_session(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> SessionStart:
    return await jobs.start_session()


async def _start_progress(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> StartProgress:
    return await jobs.start_progress(headers.get(MARK_HEADER, ""))


# Starting a session: answered at once with the mark the Phone keeps to follow the start.
START_SESSION: PhonePageAsk[SessionStart] = Ask("/sessions", _start_session)

# How a start is going, asked with the Phone's mark, until it answers with the Phone's way in or that it won't come.
START_PROGRESS: PhonePageAsk[StartProgress] = Ask("/sessions/progress", _start_progress)

# Every Phone page ask, in the order defined, each answered by the Front desk and carried by the browser half.
PHONE_PAGE_ASKS: tuple[PhonePageAsk[Any], ...] = (START_SESSION, START_PROGRESS)


async def _whether_any_session_is_live_or_starting(jobs: FrontDeskJobs, headers: Mapping[str, str]) -> DeployGateAnswer:
    return SessionLiveOrStarting() if await jobs.any_session_live_or_starting() else NoSessionLiveOrStarting()


# The deploy gate: whether any session is live or starting, asked by a merge before it deploys the Front desk.
# The Phone page never makes it, so the browser half doesn't carry it.
DEPLOY_GATE: Ask[FrontDeskJobs, DeployGateAnswer] = Ask("/deploy-gate", _whether_any_session_is_live_or_starting)


# The header a Phone page ask, such as starting a session, carries the Owner pass in.
OWNER_PASS_HEADER = "Owner-Pass"


def _anyone(request: Request) -> bool:
    # The deploy gate is asked from GitHub, which holds no Owner pass, and a start's progress answers only its mark.
    return True


def answering_at_the_front_desk(jobs: FrontDeskJobs, owner_pass: str) -> list[BaseRoute]:
    """The routes of every Phone page ask and the deploy gate. Until sign-in exists, starting a session is let in only
    when it carries `owner_pass`, the Owner pass; asking how a start is going and the deploy gate let everyone in."""

    def carries_the_owner_pass(request: Request) -> bool:
        # Compared in constant time, as the Shared secret is, so it can't be guessed a character at a time.
        return hmac.compare_digest(request.headers.get(OWNER_PASS_HEADER, "").encode(), owner_pass.encode())

    return [
        *answering((START_SESSION,), jobs, carries_the_owner_pass),
        *answering((START_PROGRESS, DEPLOY_GATE), jobs, _anyone),
    ]
