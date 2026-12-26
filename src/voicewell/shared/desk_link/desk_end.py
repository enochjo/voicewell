import logging
from typing import Protocol

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import BaseRoute, Route

from voicewell.shared.desk_link import (
    CODE_PATH,
    SESSION_PATH,
    ForgetVoice,
    FromSession,
    KeepVoice,
    KeptVoice,
    Orders,
    ReadVoices,
    SessionNow,
    VoiceChange,
    VoiceForgotten,
    VoicesKept,
    secret_carried,
)
from voicewell.shared.wire import read_any_version, written

log = logging.getLogger(__name__)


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
            Route(SESSION_PATH, self._answered, methods=["POST"]),
            Route(CODE_PATH, self._hand_out_the_code),
        ]

    async def _answered(self, request: Request) -> Response:
        session = self._jobs.carrying(secret_carried(request.headers))
        if session is None:
            return Response(status_code=401)
        try:
            said = read_any_version((await request.body()).decode(), FromSession)
        except ValueError:
            log.exception("A session said something unreadable")
            return Response(status_code=400)
        answer = self._answer(session, said)
        if answer is None:
            return Response(status_code=503)
        return Response(written(answer), media_type="application/json")

    async def _hand_out_the_code(self, request: Request) -> Response:
        session = self._jobs.carrying(secret_carried(request.headers))
        if session is None or not self._jobs.may_have_the_code(session):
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
