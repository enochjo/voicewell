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


def desk_end[Session](jobs: DeskJobs[Session], code: bytes) -> list[BaseRoute]:
    async def answered(request: Request) -> Response:
        session = jobs.carrying(secret_carried(request.headers))
        if session is None:
            return Response(status_code=401)
        try:
            said = read_any_version((await request.body()).decode(), FromSession)
        except ValueError:
            log.exception("A session said something unreadable")
            return Response(status_code=400)
        answer = _answer(jobs, session, said)
        if answer is None:
            return Response(status_code=503)
        return Response(written(answer), media_type="application/json")

    async def hand_out_the_code(request: Request) -> Response:
        session = jobs.carrying(secret_carried(request.headers))
        if session is None or not jobs.may_have_the_code(session):
            return Response(status_code=401)
        return Response(code, media_type="application/gzip")

    return [
        Route(SESSION_PATH, answered, methods=["POST"]),
        Route(CODE_PATH, hand_out_the_code),
    ]


def _answer[Session](
    jobs: DeskJobs[Session], session: Session, said: FromSession
) -> Orders | VoicesKept | KeptVoice | VoiceForgotten | None:
    match said:
        case SessionNow():
            return jobs.heard_from(session, said)
        case ReadVoices():
            return VoicesKept(jobs.voices(session))
        case KeepVoice() | ForgetVoice():
            return jobs.change_voice(session, said)
