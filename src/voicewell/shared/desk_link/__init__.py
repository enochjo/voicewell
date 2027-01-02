import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import NewType, Protocol, overload

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import BaseRoute, Route

from voicewell.shared.clock import Clock
from voicewell.shared.tasks import first_done
from voicewell.shared.wire import read_any_version, written

__all__ = [
    "CODE_PATH",
    "HAIKU",
    "NO_HAIKU",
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
    "SessionKey",
    "SessionKeys",
    "SessionNow",
    "SessionOrder",
    "SessionSecret",
    "VoiceChange",
    "VoiceForgotten",
    "VoiceId",
    "VoicesAsRead",
    "based_on",
    "keep_calling_in",
    "secret_header",
    "what_stands",
]

log = logging.getLogger(__name__)

SESSION_PORT = 8080

_CALLS_EVERY_SECONDS = 10
_TELLS_ITS_END_EVERY_SECONDS = 2


HostKey = NewType("HostKey", str)
GuestKey = NewType("GuestKey", str)
SessionSecret = NewType("SessionSecret", str)
type SessionKey = HostKey | GuestKey
VoiceId = NewType("VoiceId", str)


@dataclass(frozen=True)
class SessionKeys:
    host_key: HostKey
    guest_key: GuestKey


@dataclass(frozen=True)
class SessionOrder:
    session_secret: SessionSecret
    front_desk_address: str
    host_key: HostKey
    guest_key: GuestKey
    end_by: datetime
    anthropic_api_key: str

    @property
    def keys(self) -> SessionKeys:
        return SessionKeys(self.host_key, self.guest_key)


HAIKU = "claude-haiku-5-5"


@dataclass(frozen=True)
class HaikuUse:
    model: str
    input_tokens: int
    output_tokens: int

    def and_more(self, input_tokens: int, *, output_tokens: int) -> "HaikuUse":
        return HaikuUse(self.model, self.input_tokens + input_tokens, self.output_tokens + output_tokens)


NO_HAIKU = HaikuUse(HAIKU, 0, 0)


@dataclass(frozen=True)
class SessionNow:
    haiku: HaikuUse
    ended_ago: timedelta | None


@dataclass(frozen=True)
class Orders:
    credits_low: bool
    end: bool


@dataclass(frozen=True)
class EnrolledVoice:
    id: VoiceId
    name: str
    voiceprint: tuple[float, ...]


@dataclass(frozen=True)
class VoiceForgotten:
    pass


class FrontDesk(Protocol):
    async def call_in(self, now: SessionNow) -> Orders | None: ...

    async def voices(self) -> tuple[EnrolledVoice, ...] | None: ...

    async def keep_voice(self, voice: EnrolledVoice) -> EnrolledVoice | VoiceForgotten | None: ...

    async def forget_voice(self, voice_id: VoiceId) -> EnrolledVoice | VoiceForgotten | None: ...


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
        if orders is not None:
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


@dataclass(frozen=True)
class KeptVoice:
    voice: EnrolledVoice
    version: int


@dataclass(frozen=True)
class VoicesKept:
    voices: tuple[KeptVoice, ...]


@dataclass(frozen=True)
class KeepVoice:
    voice: EnrolledVoice
    version: int | None

    @property
    def voice_id(self) -> VoiceId:
        return self.voice.id

    @property
    def once_kept(self) -> KeptVoice:
        return KeptVoice(self.voice, (self.version or 0) + 1)


@dataclass(frozen=True)
class ForgetVoice:
    voice_id: VoiceId
    version: int | None


type VoiceChange = KeepVoice | ForgetVoice


def what_stands(kept: KeptVoice | VoiceForgotten | None, change: VoiceChange) -> KeptVoice | VoiceForgotten:
    if isinstance(kept, VoiceForgotten):
        return kept
    match change:
        case KeepVoice(_, version):
            if kept is not None and version != kept.version:
                return kept
            return change.once_kept
        case ForgetVoice(_, version):
            if kept is not None and version not in (None, kept.version):
                return kept
            return VoiceForgotten()


class VoicesAsRead:
    def __init__(self) -> None:
        self._versions: dict[VoiceId, int] = {}

    @overload
    def reads(self, voice_id: VoiceId, stands: KeptVoice) -> EnrolledVoice: ...

    @overload
    def reads(self, voice_id: VoiceId, stands: KeptVoice | VoiceForgotten) -> EnrolledVoice | VoiceForgotten: ...

    def reads(self, voice_id: VoiceId, stands: KeptVoice | VoiceForgotten) -> EnrolledVoice | VoiceForgotten:
        if isinstance(stands, VoiceForgotten):
            self._versions.pop(voice_id, None)
            return stands
        self._versions[voice_id] = stands.version
        return stands.voice

    def keeps(self, voice: EnrolledVoice) -> KeepVoice:
        return KeepVoice(voice, self._versions.get(voice.id))

    def forgets(self, voice_id: VoiceId) -> ForgetVoice:
        return ForgetVoice(voice_id, self._versions.get(voice_id))


def based_on(kept: KeptVoice, change: VoiceChange) -> VoiceChange:
    return replace(change, version=kept.version)


type FromSession = SessionNow | ReadVoices | VoiceChange

SESSION_PATH = "/session"
CODE_PATH = "/session/code"


def secret_header(session_secret: SessionSecret) -> dict[str, str]:
    return {"Authorization": f"Bearer {session_secret}"}


def _secret_carried(headers: Mapping[str, str]) -> SessionSecret:
    return SessionSecret(headers.get("Authorization", "").removeprefix("Bearer "))


class DeskJobs[Session](Protocol):
    def carrying(self, session_secret: SessionSecret) -> Session | None: ...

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
            session = self._jobs.carrying(_secret_carried(request.headers))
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
