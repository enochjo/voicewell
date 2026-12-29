import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import NewType, Protocol

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import BaseRoute, Route

from voicewell.shared.clock import Clock
from voicewell.shared.desk_link.voices import (
    EnrolledVoice,
    ForgetVoice,
    KeepVoice,
    KeptVoice,
    VoiceAnswer,
    VoiceChange,
    VoiceForgotten,
    VoiceId,
    VoicesKept,
    voice_saved,
    what_stands,
)
from voicewell.shared.tasks import Failed, first_done
from voicewell.shared.wire import read_any_version, written

__all__ = [
    "CODE_PATH",
    "HAIKU",
    "SESSION_PORT",
    "DeskEnd",
    "EnrolledVoice",
    "ForgetVoice",
    "FrontDesk",
    "GuestKey",
    "HaikuUse",
    "HostKey",
    "KeepVoice",
    "KeptVoice",
    "Orders",
    "PageKey",
    "SessionNow",
    "SessionOrder",
    "VoiceAnswer",
    "VoiceChange",
    "VoiceForgotten",
    "VoiceId",
    "keep_calling_in",
    "secret_header",
    "voice_saved",
    "what_stands",
]

log = logging.getLogger(__name__)

SESSION_PORT = 8080

_CALLS_EVERY_SECONDS = 10
_TELLS_ITS_END_EVERY_SECONDS = 2


HostKey = NewType("HostKey", str)
GuestKey = NewType("GuestKey", str)
type PageKey = HostKey | GuestKey


@dataclass(frozen=True)
class SessionOrder:
    session_secret: str
    front_desk_address: str
    host_key: HostKey
    guest_key: GuestKey
    end_by: datetime
    anthropic_api_key: str


HAIKU = "claude-haiku-5-5"


@dataclass(frozen=True)
class HaikuUse:
    model: str
    input_tokens: int
    output_tokens: int

    def and_more(self, input_tokens: int, *, output_tokens: int) -> "HaikuUse":
        return HaikuUse(self.model, self.input_tokens + input_tokens, self.output_tokens + output_tokens)


@dataclass(frozen=True)
class SessionNow:
    haiku: HaikuUse
    ended_ago: timedelta | None


@dataclass(frozen=True)
class Orders:
    credits_low: bool
    end: bool


class FrontDesk(Protocol):
    async def call_in(self, now: SessionNow) -> Orders | Failed: ...

    async def voices(self) -> tuple[EnrolledVoice, ...] | Failed: ...

    async def keep_voice(self, voice: EnrolledVoice) -> VoiceAnswer | Failed: ...

    async def forget_voice(self, voice_id: VoiceId) -> VoiceAnswer | Failed: ...


async def keep_calling_in(
    front_desk: FrontDesk,
    clock: Clock,
    haiku: Callable[[], HaikuUse],
    *,
    ended: asyncio.Future[datetime],
    told: Callable[[Orders], None],
) -> None:
    while True:
        ended_ago = clock.now() - ended.result() if ended.done() else None
        orders = await front_desk.call_in(SessionNow(haiku(), ended_ago))
        if not isinstance(orders, Failed):
            told(orders)
            if ended_ago is not None:
                return
        if ended_ago is not None:
            await clock.sleep(_TELLS_ITS_END_EVERY_SECONDS)
            continue
        await first_done(clock.sleep(_CALLS_EVERY_SECONDS), ended)


@dataclass(frozen=True)
class ReadVoices:
    pass


type FromSession = SessionNow | ReadVoices | VoiceChange

SESSION_PATH = "/session"
CODE_PATH = "/session/code"


def secret_header(session_secret: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {session_secret}"}


def _secret_carried(headers: Mapping[str, str]) -> str | None:
    carried = headers.get("Authorization")
    return None if carried is None else carried.removeprefix("Bearer ")


class DeskJobs[Session](Protocol):
    def carrying(self, session_secret: str) -> Session | None: ...

    def may_have_the_code(self, session: Session) -> bool: ...

    def heard_from(self, session: Session, now: SessionNow) -> Orders | None: ...

    def voices(self, session: Session) -> tuple[KeptVoice, ...]: ...

    def change_voice(self, session: Session, change: VoiceChange) -> KeptVoice | VoiceForgotten: ...


class DeskEnd[Session]:
    def __init__(self, jobs: DeskJobs[Session], code: bytes) -> None:
        self._jobs = jobs
        self._code = code

    @property
    def routes(self) -> list[BaseRoute]:
        return [
            self._of_its_session(SESSION_PATH, self._answered, method="POST"),
            self._of_its_session(CODE_PATH, self._hand_out_the_code, method="GET"),
        ]

    def _of_its_session(
        self, path: str, job: Callable[[Request, Session], Awaitable[Response]], *, method: str
    ) -> Route:
        async def by_session(request: Request) -> Response:
            secret = _secret_carried(request.headers)
            session = None if secret is None else self._jobs.carrying(secret)
            return Response(status_code=401) if session is None else await job(request, session)

        return Route(path, by_session, methods=[method])

    async def _answered(self, request: Request, session: Session) -> Response:
        try:
            said = read_any_version((await request.body()).decode(), FromSession)
        except ValueError:
            log.exception("A session said something unreadable")
            return Response(status_code=400)
        answer = self._answer(session, said)
        if answer is None:
            return Response(status_code=503)
        return Response(written(answer), media_type="application/json")

    async def _hand_out_the_code(self, _request: Request, session: Session) -> Response:
        if not self._jobs.may_have_the_code(session):
            return Response(status_code=401)
        return Response(self._code, media_type="application/gzip")

    def _answer(self, session: Session, said: FromSession) -> Orders | VoicesKept | KeptVoice | VoiceForgotten | None:
        match said:
            case SessionNow():
                return self._jobs.heard_from(session, said)
            case ReadVoices():
                return VoicesKept(self._jobs.voices(session))
            case KeepVoice() | ForgetVoice():
                return self._jobs.change_voice(session, said)
