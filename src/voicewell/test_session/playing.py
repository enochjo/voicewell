import asyncio
import dataclasses
import functools
from collections.abc import AsyncGenerator, Callable, Coroutine, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import override

import httpx2
from starlette.applications import Starlette

from voicewell.played_table import IN_STEP, MeteredAnsweredAfter, Mic, Phone, SimulatedPhone, Table, an_order, table
from voicewell.session import HowPlayed, Outside, as_shipped
from voicewell.session.bubbles import load_glotlid
from voicewell.session.bubbles.punctuator import Punctuator, WordsAsHeard
from voicewell.session.bubbles.translator import MeteredTranslator
from voicewell.session.bubbles.translator.fake import FakeTranslator
from voicewell.session.hearing import Listener
from voicewell.session.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.session.phones.messages import SessionEnded, ToPhone
from voicewell.session.transcript import NothingRemembered
from voicewell.shared.clock.stepped import SettlingLoop, SteppedClock
from voicewell.shared.desk_link import (
    FrontDesk,
    KeepVoice,
    KeptVoice,
    Orders,
    SessionNow,
    VoiceChange,
    VoiceForgotten,
)
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.desk_link.desk_end import DeskEnd
from voicewell.shared.desk_link.fake import FakeFrontDesk

ROOM: Mapping[str, float] = {name: 0.1 for phone in ("host", "guest", "third") for name in (phone, f"{phone} 2")}


MINUTE = 60.0


def played[**P](situation: Callable[P, Coroutine[object, object, None]]) -> Callable[P, None]:

    @functools.wraps(situation)
    def test(*args: P.args, **kwargs: P.kwargs) -> None:
        asyncio.run(situation(*args, **kwargs), loop_factory=SettlingLoop)

    return test


def answering(translator: MeteredTranslator, after: float = 0.3) -> Callable[[SteppedClock], MeteredTranslator]:
    return lambda clock: MeteredAnsweredAfter(after, translator, clock)


def a_session(
    heard: Sequence[Said] | Listener = (),
    *,
    front_desk: FrontDesk | None = None,
    translator: Callable[[SteppedClock], MeteredTranslator] | None = None,
    how: HowPlayed | None = None,
    punctuator: Punctuator | None = None,
) -> AbstractAsyncContextManager[Table]:
    listener = FakeListener(heard, ("the Listener's fake",)) if isinstance(heard, Sequence) else heard
    translated = translator or answering(FakeTranslator(SteppedClock(), 0))

    def outside(clock: SteppedClock) -> Outside:
        desk = front_desk or FakeFrontDesk()
        written = punctuator or WordsAsHeard()
        return Outside(listener, translated(clock), desk, clock, NothingRemembered(), written, load_glotlid)

    return table(outside, how or as_shipped())


async def the_host(session: Table, reads: str = "eng_Latn", *, name: str = "host") -> Phone:
    phone = await session.arrive(name, key=session.order.host_key, simulated=IN_STEP)
    await phone.choose(reads)
    return phone


async def a_guest(
    session: Table, reads: str = "eng_Latn", *, name: str = "guest", simulated: SimulatedPhone | None = None
) -> Phone:
    phone = await session.arrive(
        name, key=session.order.guest_key, simulated=simulated or dataclasses.replace(IN_STEP, clock_offset=55.0)
    )
    await phone.choose(reads)
    return phone


async def taps(phone: Phone, hears: Mic) -> None:
    await phone.tap(hears, phone.now)


def shown(phone: Phone) -> list[str]:
    return [
        " ".join(
            [
                *bubble.final,
                *bubble.partial,
                *(["…"] if bubble.speaking else []),
                *(["(not translated)"] if bubble.not_translated else []),
            ]
        )
        for bubble in phone.screen.bubbles
    ]


def who_said(phone: Phone) -> list[tuple[str, str]]:
    screen = phone.screen
    return [
        ("nobody yet" if bubble.voice is None else screen.names.get(bubble.voice, f"Voice {bubble.voice}"), words)
        for bubble, words in zip(screen.bubbles, shown(phone), strict=True)
    ]


def all_words(phone: Phone) -> str:
    return " ".join(shown(phone))


def told[Told: ToPhone](phone: Phone, kind: type[Told]) -> list[Told]:
    return [each.message for each in phone.received if isinstance(each.message, kind)]


def has_ended_on(phone: Phone) -> bool:
    return bool(told(phone, SessionEnded))


def names_kept(front_desk: FakeFrontDesk) -> list[str]:
    return sorted(voice.name for voice in front_desk.voices_kept.values())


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


@asynccontextmanager
async def ann_heard_by_the_host(desk: Desk) -> AsyncGenerator[tuple[Table, Phone], None]:
    script = [Said("Ann", 1.0, "shall we start", ROOM)]
    async with a_session(script, front_desk=desk.reached_by_a_session()) as session:
        host = await the_host(session)
        await taps(host, sound_at(script, "host"))
        await session.play_for(7)
        yield session, host
