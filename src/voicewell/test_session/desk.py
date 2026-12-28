import asyncio
from typing import override

import httpx2
from starlette.applications import Starlette

from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.desk_link import KeepVoice, KeptVoice, Orders, SessionNow, VoiceChange, VoiceForgotten
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.desk_link.desk_end import DeskEnd
from voicewell.test_session.played_table import an_order


class Desk:
    def __init__(self) -> None:
        self.answers_are_lost = False
        self.fails_to_keep_voices = False
        self.calls: list[SessionNow] = []
        self.called = asyncio.Event()
        self.kept: dict[str, KeptVoice] = {}
        self.web = Starlette(routes=DeskEnd(self, b"").routes)

    def reached_by_a_session(self) -> FrontDeskOverTheWeb:
        return FrontDeskOverTheWeb(an_order(SteppedClock()), lambda: _Line(self))

    def carrying(self, session_secret: str) -> str | None:
        return session_secret if session_secret == an_order(SteppedClock()).session_secret else None

    def may_have_the_code(self, _session: str) -> bool:
        return False

    def heard_from(self, _session: str, now: SessionNow) -> Orders:
        self.calls.append(now)
        self.called.set()
        return Orders(credits_low=False, end=False)

    def voices(self, _session: str) -> tuple[KeptVoice, ...]:
        return tuple(self.kept.values())

    def change_voice(self, _session: str, change: VoiceChange) -> KeptVoice | VoiceForgotten:
        if self.fails_to_keep_voices:
            raise OSError("the disk is full")
        assert isinstance(change, KeepVoice), "no test here has a voice forgotten"
        kept = self.kept.get(change.voice.id)
        if kept is not None and kept.voice == change.voice:
            return kept
        if change.version != (None if kept is None else kept.version):
            return kept or VoiceForgotten()
        now = self.kept[change.voice.id] = KeptVoice(change.voice, (change.version or 0) + 1)
        return now


class _Line(httpx2.AsyncBaseTransport):
    def __init__(self, desk: Desk) -> None:
        self._desk = desk
        self._answers = httpx2.ASGITransport(app=desk.web, raise_app_exceptions=False)

    @override
    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        answer = await self._answers.handle_async_request(request)
        if self._desk.answers_are_lost:
            raise httpx2.ReadError("the answer was lost")
        return answer
