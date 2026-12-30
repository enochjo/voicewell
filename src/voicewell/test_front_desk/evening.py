import asyncio
import functools
import hashlib
import re
from base64 import b64encode
from collections.abc import Callable, Coroutine, Mapping
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Concatenate, Protocol, override

import httpx2

from voicewell.front_desk.accounts.google import GoogleAccount
from voicewell.front_desk.credits.stripe.fake import StripesCall
from voicewell.front_desk.faked import FakedVoicewell, Line
from voicewell.front_desk.main import STRIPE_PATH
from voicewell.front_desk.website import asks
from voicewell.gpus import Card
from voicewell.gpus.runpod.fake import FakeGpu
from voicewell.hosting import page_asks
from voicewell.hosting.groups import Group, GroupId
from voicewell.hosting.page_asks import (
    Ask,
    Hosting,
    OnItsWay,
    Ready,
    Record,
    SessionOver,
    SignInMark,
    SpeechModelsOffered,
    StartFailed,
    Visiting,
    YourSession,
)
from voicewell.shared.clock.fake import SettlingLoop, SteppedClock
from voicewell.shared.desk_link import (
    CODE_PATH,
    NO_HAIKU,
    EnrolledVoice,
    GuestKey,
    HostKey,
    Orders,
    SessionKey,
    SessionOrder,
    SessionSecret,
    VoiceId,
    keep_calling_in,
    secret_header,
)
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.settings import read_settings
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.wire import read_exactly, written

A5000 = Card("NVIDIA RTX A5000", Decimal("0.60"), 24, "NVIDIA")


ANN, BOB = EnrolledVoice(VoiceId("ann"), "Ann", (0.5, 0.25)), EnrolledVoice(VoiceId("bob"), "Bob", (0.25, 0.5))


BOOTS_IN = 10


NEVER = 1e6


class Voicewell(FakedVoicewell):
    def __init__(self, disk: Path) -> None:
        self.clock = SteppedClock()
        super().__init__(self.clock, disk, self._on_a_gpu)
        self.runpod.offers(A5000)
        self.cloudflare.serves(self.is_served)
        self.sessions: list[OnItsGpu] = []
        self.ready_in: float = 90

    def is_served(self, name: str) -> bool:
        return any(one.gpu.name == name and one.serves for one in self.sessions)

    async def passes(self, *, minutes: float = 0, seconds: float = 0) -> None:
        await self.clock.run_on(minutes * 60 + seconds)

    async def until(self, minutes: int, *, seconds: int = 0) -> None:
        await self.clock.run_on((at(minutes, seconds=seconds) - self.clock.now()).total_seconds())

    async def told_by_stripe(self, called: StripesCall) -> int:
        return (await Line(self).asks("POST", path=STRIPE_PATH, body=called.body, headers=called.headers)).status_code

    async def fetches_the_code(self, secret: SessionSecret) -> httpx2.Response:
        return await Line(self).asks("GET", path=CODE_PATH, body=b"", headers=secret_header(secret))

    async def signed_in(self, name: str) -> "Page":
        page = Page(self)
        shown = await page.ask(asks.SIGN_IN, asks.SignIn(self.google.signed(google_account(name))))
        assert isinstance(shown, page_asks.AccountShown)
        page.sign_in = shown.sign_in
        return page

    async def host(self, name: str = "Enoch", *, gift: str = "5") -> "Page":
        page = await self.signed_in(name)
        page.group = await page.makes("Book club")
        self.owner_runs("gift", google_account(name).email, gift, "to try it")
        return page

    async def _on_a_gpu(self, settings: Mapping[str, str]) -> None:
        gpu = next(gpu for gpu in self.runpod.gpus if gpu.settings is settings)
        if "SESSION_SECRET" not in settings:
            await asyncio.Event().wait()
        session = OnItsGpu(self, gpu, settings)
        self.sessions.append(session)
        await session.runs(self.ready_in)


class Page:
    def __init__(self, voicewell: Voicewell) -> None:
        self._voicewell = voicewell
        self.sign_in = SignInMark("")
        self.group = Group(GroupId(0), "")

    async def ask[Asked: Record, Answer: Record](self, ask: Ask[Asked, Answer], asked: Asked) -> Answer:
        answer = await self._answered(ask.path, asked)
        assert answer.status_code == httpx2.codes.OK, f"{asked} was refused"
        read = read_exactly(answer.text, ask.answers)
        assert read is not None, f"{asked} was answered {answer.text}"
        return read

    async def is_refused[Asked: Record, Answer: Record](self, ask: Ask[Asked, Answer], asked: Asked) -> bool:
        return (await self._answered(ask.path, asked)).status_code == httpx2.codes.BAD_REQUEST

    async def _answered(self, path: str, asked: Record) -> httpx2.Response:
        return await Line(self._voicewell).asks("POST", path=path, body=written(asked), headers={})

    async def account(self) -> page_asks.AccountShown:
        shown = await self.ask(page_asks.SEE_ACCOUNT, page_asks.SeeAccount(self.sign_in))
        assert isinstance(shown, page_asks.AccountShown)
        return shown

    async def makes(self, group: str) -> Group:
        made = await self.ask(page_asks.MAKE_GROUP, page_asks.MakeGroup(self.sign_in, group))
        assert isinstance(made, page_asks.GroupMade)
        return made.group

    async def starts(self, key: HostKey, speech_models: SpeechModels | None = None) -> YourSession:
        start = page_asks.StartSession(self.sign_in, self.group.id, key, speech_models)
        started = await self.ask(page_asks.START_SESSION, start)
        assert isinstance(started, Hosting | Visiting)
        return started

    async def follows(self, key: SessionKey) -> OnItsWay | Ready | StartFailed | SessionOver:
        return await self.ask(page_asks.FOLLOW_START, page_asks.FollowStart(key))

    async def ends(self, key: HostKey) -> None:
        await self.ask(page_asks.END_OR_CANCEL, page_asks.EndOrCancel(key))

    async def receipt(self, key: HostKey) -> dict[str, object] | None:
        answer = await self.ask(asks.SEE_RECEIPT, asks.SeeReceipt(key))
        return None if isinstance(answer, asks.NoReceiptYet) else asdict(answer)

    async def joins(self, guest_key: GuestKey) -> asks.BecameAMember | asks.MembershipRefused | page_asks.SignedOut:
        return await self.ask(asks.BECOME_A_MEMBER, asks.BecomeAMember(self.sign_in, guest_key))

    async def removes(self, member: page_asks.Member, *, group_may_go: bool = False) -> page_asks.AccountShown:
        remove = asks.RemoveMember(self.sign_in, member.group, member.account, group_may_go)
        shown = await self.ask(asks.REMOVE_MEMBER, remove)
        assert isinstance(shown, page_asks.AccountShown)
        return shown

    async def opens_checkout(self, offer: int) -> str:
        opened = await self.ask(asks.BUY, asks.Buy(self.sign_in, offer))
        assert isinstance(opened, asks.CheckoutOpened)
        return opened.address

    async def refunds(self) -> page_asks.AccountShown | asks.EndSessionFirst | page_asks.SignedOut:
        return await self.ask(asks.REFUND, asks.Refund(self.sign_in))

    async def deletes_the_account(self) -> asks.EndSessionFirst | page_asks.SignedOut:
        return await self.ask(asks.DELETE_ACCOUNT, asks.DeleteAccount(self.sign_in))


class OnItsGpu:
    def __init__(self, voicewell: Voicewell, gpu: FakeGpu, settings: Mapping[str, str]) -> None:
        self._voicewell = voicewell
        self.gpu = gpu
        self.order = read_settings(settings, SessionOrder)
        self.line = Line(voicewell)
        self.front_desk = FrontDeskOverTheWeb(self.order, lambda: self.line)
        self.serves = False
        self.haiku = NO_HAIKU
        self.orders: Orders | None = None
        self.told_to_end_at: datetime | None = None
        self._ended: asyncio.Future[datetime] = asyncio.get_running_loop().create_future()
        self.last_voice: EnrolledVoice | None = None
        self.hangs = False

    async def runs(self, ready_in: float) -> None:
        await self._voicewell.clock.sleep(BOOTS_IN)
        if (await self._voicewell.fetches_the_code(self.order.session_secret)).status_code != httpx2.codes.OK:
            await self._voicewell.clock.sleep(int(self.gpu.settings["STAYS_SECONDS_AFTER_FAILING"]))
            return
        await self._voicewell.clock.sleep(ready_in - BOOTS_IN)
        self.serves = True
        await keep_calling_in(
            self.front_desk, self._voicewell.clock, lambda: self.haiku, ended=self._ended, told=self._told
        )
        await self._voicewell.clock.sleep(20)
        if self.last_voice is not None:
            await self.front_desk.keep_voice(self.last_voice)
        if self.hangs:
            await asyncio.Event().wait()

    def ends(self) -> None:
        self._ended.set_result(self._voicewell.clock.now())

    def _told(self, orders: Orders) -> None:
        self.orders = orders
        if orders.end and not self._ended.done():
            self.told_to_end_at = self._voicewell.clock.now()
            self.ends()


class WaitedFor(ThreadPoolExecutor):
    @override
    def submit[**Given, Done](
        self, fn: Callable[Given, Done], /, *args: Given.args, **kwargs: Given.kwargs
    ) -> Future[Done]:
        done = super().submit(fn, *args, **kwargs)
        wait((done,))
        return done


class Told[**Given](Protocol):
    def __call__(self, v: Voicewell, *args: Given.args, **kwargs: Given.kwargs) -> None: ...


def on_an_evening[**Given](
    story: Callable[Concatenate[Voicewell, Given], Coroutine[object, object, None]],
) -> Told[Given]:

    def test(v: Voicewell, *args: Given.args, **kwargs: Given.kwargs) -> None:
        async def told() -> None:
            asyncio.get_running_loop().set_default_executor(WaitedFor())
            await v.opens()
            await story(v, *args, **kwargs)
            await v.closes()

        asyncio.run(told(), loop_factory=SettlingLoop)

    functools.update_wrapper(test, story)
    return test


def google_account(name: str) -> GoogleAccount:
    return GoogleAccount(f"google-{name}", name, f"{name.lower()}@voicewell.test")


def a_key(seed: str) -> HostKey:
    return HostKey(b64encode(hashlib.sha256(seed.encode()).digest()).decode())


FIRST, SECOND = a_key("first"), a_key("second")


def at(minutes: int, *, seconds: int = 0) -> datetime:
    return datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=minutes, seconds=seconds)


async def speech_models_offered_to(page: Page) -> SpeechModelsOffered:
    offered = await page.ask(page_asks.SEE_SPEECH_MODELS, page_asks.SeeSpeechModels(page.sign_in))
    assert isinstance(offered, SpeechModelsOffered)
    return offered


async def voices_shown_to(page: Page) -> list[tuple[int, str, str]]:
    return [(voice.group, voice.name, voice.whose) for voice in (await page.account()).voices]


def voices_kept(v: Voicewell) -> dict[int, list[str]]:
    listed = v.owner_runs("voices").splitlines()
    return {int(re.findall(r"\d+", line)[0]): re.findall(r"\b(?:Ann|Bob)\b", line) for line in listed}


def amounts(said: str) -> list[str]:
    return re.findall(r"-?\$\d+\.\d\d", said)


async def buys(v: Voicewell, page: Page, offer: int, *, fee_cents: int) -> None:
    assert await v.told_by_stripe(v.stripe.pay(await page.opens_checkout(offer), fee_cents)) == httpx2.codes.OK


def a_receipt(ended_at: datetime, **figures: object) -> dict[str, object]:
    return {
        "group": "Book club",
        "started_at": at(0),
        "ended_at": ended_at,
        "graphics_card": "RTX A5000",
        "hourly_price": "$0.60",
        "translator": "Haiku 5.5",
        "input_tokens": 0,
        "input_price": "$0.10",
        "output_tokens": 0,
        "output_price": "$0.50",
        "translation_cost": "$0.00",
        "out_of_credits": False,
        "speech_models": {"ctc": "3B", "llm": "1B"},
    } | figures
