import asyncio
from datetime import UTC, datetime
from typing import override

import httpx2
from starlette.applications import Starlette

from voicewell.shared.desk_link import (
    DeskEnd,
    EnrolledVoice,
    FrontDesk,
    GuestKey,
    HostKey,
    KeptVoice,
    Orders,
    SessionNow,
    SessionOrder,
    SessionSecret,
    VoiceChange,
    VoiceForgotten,
    VoiceId,
    what_stands,
)
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb

_ANY_ORDER = SessionOrder(
    SessionSecret(""), "https://front-desk.played", HostKey(""), GuestKey(""), datetime.max.replace(tzinfo=UTC), ""
)


class FakeFrontDesk(httpx2.AsyncBaseTransport):
    def __init__(self) -> None:
        self.reachable = True
        self.answers_are_lost = False
        self.fails_to_keep_voices = False
        self.orders = Orders(credits_low=False, end=False)
        self.heard: list[SessionNow] = []
        self.called = asyncio.Event()
        self.web = Starlette(routes=DeskEnd(self, b"").routes)
        self._voices: dict[VoiceId, KeptVoice | VoiceForgotten] = {}

    @property
    def voices_kept(self) -> tuple[EnrolledVoice, ...]:
        return tuple(kept.voice for kept in self.voices(""))

    def reached_by_a_session(self) -> FrontDesk:
        return FrontDeskOverTheWeb(_ANY_ORDER, lambda: self)

    @override
    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        if not self.reachable:
            raise httpx2.ConnectError("the Front desk is away")
        answer = await httpx2.ASGITransport(self.web, raise_app_exceptions=False).handle_async_request(request)
        if self.answers_are_lost:
            raise httpx2.ReadError("the answer was lost")
        return answer

    def carrying(self, session_secret: SessionSecret) -> SessionSecret:
        return session_secret

    def may_have_the_code(self, _session: str) -> bool:
        return False

    def heard_from(self, _session: str, now: SessionNow) -> Orders:
        self.heard.append(now)
        self.called.set()
        return self.orders

    def voices(self, _session: str) -> tuple[KeptVoice, ...]:
        return tuple(kept for kept in self._voices.values() if isinstance(kept, KeptVoice))

    def change_voice(self, _session: str, change: VoiceChange) -> KeptVoice | VoiceForgotten:
        if self.fails_to_keep_voices:
            raise OSError("the disk is full")
        now = self._voices[change.voice_id] = what_stands(self._voices.get(change.voice_id), change)
        return now
