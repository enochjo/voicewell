"""The Front desk's end of the link: what it serves its sessions."""

import logging
from typing import TYPE_CHECKING, Protocol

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

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

log = logging.getLogger(__name__)


class DeskJobs[Session](Protocol):
    """What the Front desk does for its sessions, each as `Session`, however it knows one."""

    def carrying(self, session_secret: str) -> Session | None:
        """The session that was started with `session_secret`, until its GPU is gone."""
        ...

    def may_have_the_code(self, session: Session) -> bool:
        """Whether `session`'s GPU, which is therefore running, may be given our code: only while the session starts."""
        ...

    def heard_from(self, session: Session, now: SessionNow) -> Orders:
        """Takes in how `session` is `now`. An older call may come after a newer, and the last is made again until answered."""
        ...

    def voices(self, session: Session) -> tuple[KeptVoice, ...]:
        """Every Enrolled voice of `session`'s Group."""
        ...

    def change_voice(self, session: Session, change: VoiceChange) -> KeptVoice | VoiceForgotten:
        """Makes `change`, unless the voice is no longer at the version it names, and answers how the voice is kept now. A
        change already made is answered so again. VoiceForgotten when it, or its Group, is gone."""
        ...


def desk_end[Session](jobs: DeskJobs[Session], code: bytes) -> list[BaseRoute]:
    """The routes where sessions reach `jobs`, and their GPUs `code`, a .tar.gz. All else gets no answer."""

    def answer(session: Session, said: FromSession) -> "DataclassInstance":
        match said:
            case SessionNow():
                return jobs.heard_from(session, said)
            case ReadVoices():
                return VoicesKept(jobs.voices(session))
            case KeepVoice() | ForgetVoice():
                return jobs.change_voice(session, said)

    async def answered(request: Request) -> Response:
        session = jobs.carrying(secret_carried(request.headers))
        if session is None:
            return Response(status_code=401)
        try:
            said = read_any_version((await request.body()).decode(), FromSession)
        except ValueError:
            log.exception("A session said something unreadable")
            return Response(status_code=400)
        return Response(written(answer(session, said)), media_type="application/json")

    async def hand_out_the_code(request: Request) -> Response:
        session = jobs.carrying(secret_carried(request.headers))
        if session is None or not jobs.may_have_the_code(session):
            return Response(status_code=401)
        return Response(code, media_type="application/gzip")

    return [
        Route(SESSION_PATH, answered, methods=["POST"]),
        Route(CODE_PATH, hand_out_the_code),
    ]
