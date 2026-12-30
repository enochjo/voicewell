import functools
import html
import re
import secrets
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from urllib.parse import urlsplit

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, Response
from starlette.routing import BaseRoute, Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

from voicewell.hosting.groups import AccountId, Groups
from voicewell.hosting.page_asks import (
    DELETE_VOICE,
    END_OR_CANCEL,
    FOLLOW_START,
    MAKE_GROUP,
    SEE_ACCOUNT,
    SEE_SPEECH_MODELS,
    SIGN_OUT,
    START_SESSION,
    AccountShown,
    AllRoomsBusy,
    Ask,
    BillingStopped,
    ByHostLink,
    BySomeoneSignedIn,
    DeleteVoice,
    EndOrCancel,
    FollowStart,
    GroupMade,
    MakeGroup,
    NotAMember,
    Ready,
    Record,
    SeeAccount,
    SeeSpeechModels,
    SessionOver,
    SignedOut,
    SignInMark,
    SignOut,
    SpeechModelsNotOffered,
    StartSession,
    YourSession,
    answer,
    answered,
    is_a_key,
)
from voicewell.hosting.phone_page import MOST_BYTES_ASKED, PageReaches, guarded
from voicewell.own_machine.reached import Reached
from voicewell.own_machine.sessions import OneAtATime

__all__ = ["CERTIFICATE_PATH", "Website"]

CERTIFICATE_PATH = "/voicewell.crt"
_THE_HOST = AccountId(1)
_ABOUT = (Path(__file__).parent / "about.html").read_text()
_TRUST = (Path(__file__).parent / "trust.html").read_text()
_STYLES = re.compile(r'<link rel="stylesheet"[^>]*>')
_SIGNED_OUT = SignedOut(ByHostLink())


class Website:
    def __init__(
        self,
        groups: Groups,
        sessions: OneAtATime,
        reached: Reached,
        *,
        secret: SignInMark,
        phone_page: Path,
    ) -> None:
        self._groups = groups
        self._sessions = sessions
        self._secret = secret
        self._reached = reached
        self._phone_page = phone_page

    def web_app(self) -> ASGIApp:
        page = Starlette(routes=[*self._routes()], max_body_size=MOST_BYTES_ASKED)

        async def page_or_session(scope: Scope, receive: Receive, send: Send) -> None:
            app = self._sessions.web if scope["type"] == "websocket" else page
            await app(scope, receive, send)

        return guarded(page_or_session, self._reaches, more_headers={})

    def _reaches(self) -> PageReaches:
        sessions = " ".join(address.replace("http", "ws", 1) for address in self._reached.addresses)
        return PageReaches(sessions, scripts="", styles="", frames="'none'")

    def _routes(self) -> list[BaseRoute]:
        return [
            answered(SEE_ACCOUNT, self._see_account),
            answered(SIGN_OUT, self._sign_out),
            self._answered_to_the_host(MAKE_GROUP, self._make_group),
            self._answered_to_the_host(DELETE_VOICE, self._delete_voice),
            self._answered_to_the_host(SEE_SPEECH_MODELS, self._see_speech_models),
            self._answered_to_the_host(START_SESSION, self._start_session),
            Route(FOLLOW_START.path, self._follow_start, methods=["POST"]),
            answered(END_OR_CANCEL, self._end_or_cancel),
            Route("/about/{anything:path}", self._about),
            *self._certificate_to_trust(),
            Mount("/", StaticFiles(directory=self._phone_page, html=True)),
        ]

    def _answered_to_the_host[Asked: BySomeoneSignedIn, Answer: Record](
        self, ask: Ask[Asked, Answer | SignedOut], job: Callable[[Asked], Awaitable[Answer | None]]
    ) -> Route:
        async def by_the_host(asked: Asked) -> Answer | SignedOut | None:
            return await job(asked) if self._is_the_hosts(asked.sign_in) else _SIGNED_OUT

        return answered(ask, by_the_host)

    def _is_the_hosts(self, mark: SignInMark) -> bool:
        return secrets.compare_digest(mark.encode(), self._secret.encode())

    async def _see_account(self, asked: SeeAccount) -> AccountShown | SignedOut:
        mark = asked.sign_in
        if mark is None or not self._is_the_hosts(mark):
            return _SIGNED_OUT
        self._sessions.host_is_here()
        return self._shown()

    async def _sign_out(self, _asked: SignOut) -> SignedOut:
        return _SIGNED_OUT

    async def _make_group(self, asked: MakeGroup) -> GroupMade:
        return GroupMade(self._groups.make(_THE_HOST, asked.name))

    async def _delete_voice(self, asked: DeleteVoice) -> AccountShown:
        self._groups.delete_voice(asked.group, asked.voice, by=_THE_HOST)
        return self._shown()

    async def _see_speech_models(self, _asked: SeeSpeechModels) -> SpeechModelsNotOffered:
        return SpeechModelsNotOffered()

    async def _start_session(self, asked: StartSession) -> YourSession | AllRoomsBusy | NotAMember | None:
        if not is_a_key(asked.host_key):
            return None
        group = next((group for group in self._groups.of(_THE_HOST) if group.id == asked.group), None)
        return NotAMember() if group is None else self._sessions.start(group, asked.host_key)

    async def _follow_start(self, request: Request) -> Response:
        addresses = self._reached.addresses
        came_by = next((each for each in addresses if urlsplit(each).hostname == request.url.hostname), addresses[0])
        return await answer(request, FOLLOW_START, functools.partial(self._progress, came_by))

    async def _progress(self, came_by: str, asked: FollowStart) -> Ready | SessionOver:
        return self._sessions.progress(asked.key, address=came_by)

    async def _end_or_cancel(self, asked: EndOrCancel) -> BillingStopped:
        await self._sessions.end(asked.host_key)
        return BillingStopped()

    async def _about(self, _request: Request) -> Response:
        shipped = (self._phone_page / "about/index.html").read_text()
        return HTMLResponse(
            _ABOUT.replace("{styles}", "\n    ".join(_STYLES.findall(shipped)))
            .replace("{sound_goes}", html.escape(self._sessions.sound_goes, quote=False))
            .replace(
                "{trust}",
                "" if self._reached.certificates is None else _TRUST.replace("{certificate}", CERTIFICATE_PATH),
            )
        )

    def _certificate_to_trust(self) -> Iterator[BaseRoute]:
        if (certificates := self._reached.certificates) is not None:
            yield Route(CERTIFICATE_PATH, functools.partial(self._hand_out, certificates.authority))

    async def _hand_out(self, certificate: bytes, _request: Request) -> Response:
        return Response(certificate, media_type="application/x-x509-ca-cert")

    def _shown(self) -> AccountShown:
        return AccountShown(
            self._secret,
            self._groups.of(_THE_HOST),
            members=None,
            voices=self._groups.voices_known_to(_THE_HOST),
            money=None,
            sound_goes=self._sessions.sound_goes,
        )
