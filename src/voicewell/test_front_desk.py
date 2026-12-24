"""The Front desk, used as its people use it: by Phone pages, sessions on their GPUs and Stripe over the web, and by the owner's
scripts/desk and scripts/gpus. Tests are filed by the job someone does. Unless one says otherwise, a session runs on a Card
that costs a cent a minute, starts at midnight as 2026 begins, and is ready 90 seconds later."""

import asyncio
import functools
import hashlib
import hmac
import inspect
import io
import json
import re
import tarfile
import traceback
from base64 import b64encode
from collections.abc import Callable, Coroutine, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import AsyncExitStack
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, Concatenate
from urllib.parse import parse_qsl

import httpx2
import pytest
from starlette.applications import Starlette

from voicewell.front_desk.accounts.google import GoogleAccount
from voicewell.front_desk.accounts.google.fake import FakeGoogleSignIn
from voicewell.front_desk.command import desk_command
from voicewell.front_desk.credits import BuyOffer
from voicewell.front_desk.credits.stripe.fake import FakeStripe
from voicewell.front_desk.groups import Group, GroupId
from voicewell.front_desk.main import STRIPE_PATH, Outside, assembled, real_outside
from voicewell.front_desk.sessions import (
    AllRoomsBusy,
    GivenToSessions,
    OnItsWay,
    Ready,
    SessionOver,
    StartFailed,
    YourSession,
)
from voicewell.front_desk.sessions.cloudflare.fake import FakeCloudflare
from voicewell.front_desk.trials import played
from voicewell.front_desk.website import asks
from voicewell.front_desk.website.asks import Ask
from voicewell.gpus import SESSIONS, Card, GpuState
from voicewell.gpus.command import gpus_command
from voicewell.gpus.runpod.fake import FakeGpu, FakeRunPod, Trouble
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.desk_link import (
    CODE_PATH,
    EnrolledVoice,
    HaikuUse,
    Orders,
    SessionNow,
    SessionOrder,
    VoiceForgotten,
    keep_calling_in,
    secret_header,
)
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.home_shelf.fake import FakeHomeShelf
from voicewell.shared.settings import read_settings
from voicewell.shared.wire import read_exactly, written

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

ADDRESS = "https://voicewell.test"
# A cent a minute.
A5000 = Card("NVIDIA RTX A5000", Decimal("0.60"), 24, "NVIDIA")
HAIKU = "claude-haiku-5-5"
ANN, BOB = EnrolledVoice("ann", "Ann", (0.5, 0.25)), EnrolledVoice("bob", "Bob", (0.25, 0.5))
# How many seconds a GPU takes to begin its start script, and more than any story lasts.
BOOTS_IN = 10
NEVER = 1e6


class Voicewell:
    """The Front desk on the systems `outside`, open or not, with the sessions running on the GPUs it rented."""

    def __init__(self, outside: Outside, clock: SteppedClock) -> None:
        self.outside = outside
        self.clock = clock
        # What it serves, while it is open.
        self.app: Starlette | None = None
        self._open = AsyncExitStack[bool | None]()
        # Every session whose GPU has begun, in the order they did, and how many seconds after being rented the next is ready.
        self.sessions: list[OnItsGpu] = []
        self.ready_in: float = 90

    async def opens(self) -> None:
        """Starts the Front desk's program, for the first time or again, on what the last one left on its disk."""
        app = assembled(self.outside).web_app()
        # As the server that runs it does, which starts its work.
        await self._open.enter_async_context(app.router.lifespan_context(app))
        self.app = app

    async def closes(self) -> None:
        self.app = None
        await self._open.aclose()

    async def passes(self, *, minutes: float = 0, seconds: float = 0) -> None:
        await self.clock.run_on(minutes * 60 + seconds)

    async def until(self, minutes: int, seconds: int = 0) -> None:
        """Lets time pass until so long after midnight."""
        await self.clock.run_on((at(minutes, seconds) - self.clock.now()).total_seconds())

    def owner_runs(self, *words: str) -> str:
        """What scripts/desk prints, run beside the Front desk."""
        return desk_command(words, assembled(self.outside))

    async def told_by_stripe(self, body: bytes, headers: Mapping[str, str]) -> int:
        async with httpx2.AsyncClient(base_url=ADDRESS, transport=Line(self)) as client:
            return (await client.post(STRIPE_PATH, content=body, headers=dict(headers))).status_code

    async def fetches_the_code(self, secret: str) -> httpx2.Response:
        async with httpx2.AsyncClient(base_url=ADDRESS, transport=Line(self)) as client:
            return await client.get(CODE_PATH, headers=secret_header(secret))


class Evening(Voicewell):
    """Voicewell on fakes of all that lies outside it."""

    def __init__(self, disk: Path) -> None:
        clock = SteppedClock.settling()
        self.runpod = FakeRunPod(clock, [A5000], program=self._on_a_gpu)
        self.cloudflare = FakeCloudflare(clock)
        self.cloudflare.serves = lambda name: any(one.gpu.name == name and one.serves for one in self.sessions)
        self.google = FakeGoogleSignIn("voicewell-client")
        self.stripe = FakeStripe(test_mode=False)
        self.shelf = FakeHomeShelf(clock)
        given = GivenToSessions(ADDRESS, "anthropic-key", "hf-token")
        super().__init__(
            Outside(
                clock=clock,
                runpod=self.runpod,
                cloudflare=self.cloudflare,
                google=self.google,
                stripe=self.stripe,
                shelf=self.shelf,
                disk=disk,
                phone_page=disk,
                owner_email="owner@voicewell.test",
                given_to_sessions=given,
            ),
            clock,
        )

    async def signed_in(self, name: str) -> "Page":
        """The page of a Phone that `name` just signed in on."""
        page = Page(self)
        shown = await page.ask(asks.SIGN_IN, asks.SignIn(self.google.signed(google_account(name))))
        assert isinstance(shown, asks.AccountShown)
        page.sign_in = shown.sign_in
        return page

    async def host(self, name: str = "Enoch", gift: str = "5") -> "Page":
        """The page of `name`, just signed in, given `gift` dollars, with a Group of their own to start sessions for."""
        page = await self.signed_in(name)
        page.group = await page.makes("Book club")
        self.owner_runs("gift", google_account(name).email, gift, "to try it")
        return page

    async def _on_a_gpu(self, settings: Mapping[str, str]) -> None:
        gpu = next(gpu for gpu in self.runpod.gpus if gpu.settings is settings)
        # A GPU a test rented itself runs nothing of ours.
        if "SESSION_SECRET" not in settings:
            await asyncio.Event().wait()
        session = OnItsGpu(self, gpu, settings)
        self.sessions.append(session)
        await session.runs(self.ready_in)


class Page:
    """A Phone page open on one Phone, signed in to an Account while it keeps `sign_in`."""

    def __init__(self, voicewell: Voicewell) -> None:
        self._voicewell = voicewell
        self.sign_in = ""
        # The Group it starts sessions for.
        self.group = Group(GroupId(0), "")

    async def ask[Asked: DataclassInstance, Answer](self, ask: Ask[Asked, Answer], asked: Asked) -> Answer:
        """What the Front desk answers, read as strictly as a page reads it."""
        answer = await self._answered(ask, asked)
        assert answer.status_code == 200, f"{asked} was refused"
        read = read_exactly(answer.text, ask.answers)
        assert read is not None, f"{asked} was answered {answer.text}"
        return read

    async def is_refused[Asked: DataclassInstance, Answer](self, ask: Ask[Asked, Answer], asked: Asked) -> bool:
        """Whether an ask no page of ours would make gets no answer."""
        return (await self._answered(ask, asked)).status_code == 400

    async def _answered(self, ask: Ask[Any, Any], asked: "DataclassInstance") -> httpx2.Response:
        async with httpx2.AsyncClient(base_url=ADDRESS, transport=Line(self._voicewell)) as client:
            return await client.post(ask.path, content=written(asked))

    async def account(self) -> asks.AccountShown:
        shown = await self.ask(asks.SEE_ACCOUNT, asks.SeeAccount(self.sign_in))
        assert isinstance(shown, asks.AccountShown)
        return shown

    async def makes(self, group: str) -> Group:
        made = await self.ask(asks.MAKE_GROUP, asks.MakeGroup(self.sign_in, group))
        assert isinstance(made, asks.GroupMade)
        return made.group

    async def starts(self, key: str) -> YourSession:
        """Taps Start with the Host key `key`."""
        started = await self.ask(asks.START_SESSION, asks.StartSession(self.sign_in, self.group.id, key))
        assert isinstance(started, YourSession)
        return started

    async def follows(self, key: str) -> OnItsWay | Ready | StartFailed | SessionOver:
        return await self.ask(asks.FOLLOW_START, asks.FollowStart(key))

    async def ends(self, key: str) -> None:
        await self.ask(asks.END_OR_CANCEL, asks.EndOrCancel(key))

    async def receipt(self, key: str) -> dict[str, object] | None:
        answer = await self.ask(asks.SEE_RECEIPT, asks.SeeReceipt(key))
        return None if isinstance(answer, asks.NoReceiptYet) else asdict(answer)

    async def joins(self, guest_key: str) -> asks.BecameAMember | asks.MembershipRefused | asks.SignedOut:
        return await self.ask(asks.BECOME_A_MEMBER, asks.BecomeAMember(self.sign_in, guest_key))

    async def opens_checkout(self, offer: int) -> str:
        """Taps Buy's offer number `offer`, and answers the address of Stripe's page for it."""
        opened = await self.ask(asks.BUY, asks.Buy(self.sign_in, offer))
        assert isinstance(opened, asks.CheckoutOpened)
        return opened.address

    async def refunds(self) -> asks.AccountShown | asks.EndSessionFirst | asks.SignedOut:
        return await self.ask(asks.REFUND, asks.Refund(self.sign_in))

    async def deletes_the_account(self) -> asks.EndSessionFirst | asks.SignedOut:
        return await self.ask(asks.DELETE_ACCOUNT, asks.DeleteAccount(self.sign_in))


class OnItsGpu:
    """A session on the `gpu` rented for it, which does toward the Front desk what a real one does."""

    def __init__(self, voicewell: Voicewell, gpu: FakeGpu, settings: Mapping[str, str]) -> None:
        self._voicewell = voicewell
        self.gpu = gpu
        self.order = read_settings(settings, SessionOrder)
        self.front_desk = FrontDeskOverTheWeb(self.order, lambda: Line(voicewell, self))
        # Whether Phones could be let in, once it is set up.
        self.serves = False
        # Set, nothing it says reaches the Front desk; and how many answers of the Front desk's next get lost.
        self.cut_off = False
        self.answers_to_lose = 0
        # Haiku's use so far, and what the Front desk last told it, with when it was told to end.
        self.haiku = HaikuUse(HAIKU, 0, 0)
        self.orders: Orders | None = None
        self.told_to_end_at: datetime | None = None
        self._ended: asyncio.Future[datetime] = asyncio.get_running_loop().create_future()
        # A voice it saves 20 s after its end was heard, after which it leaves, unless it `hangs`.
        self.last_voice: EnrolledVoice | None = None
        self.hangs = False

    async def runs(self, ready_in: float) -> None:
        await self._voicewell.clock.sleep(BOOTS_IN)
        if (await self._voicewell.fetches_the_code(self.order.session_secret)).status_code != 200:
            # As start.sh does, so there is a log to read.
            await self._voicewell.clock.sleep(90)
            return
        await self._voicewell.clock.sleep(ready_in - BOOTS_IN)
        self.serves = True
        await keep_calling_in(self.front_desk, self._voicewell.clock, lambda: self.haiku, self._ended, self._told)
        await self._voicewell.clock.sleep(20)
        if self.last_voice is not None:
            await self.front_desk.keep_voice(self.last_voice)
        if self.hangs:
            await asyncio.Event().wait()

    def ends(self) -> None:
        """Its Host ends it from within, or it ends itself."""
        self._ended.set_result(self._voicewell.clock.now())

    def _told(self, orders: Orders) -> None:
        self.orders = orders
        if orders.end and not self._ended.done():
            self.told_to_end_at = self._voicewell.clock.now()
            self.ends()


class Line(httpx2.AsyncBaseTransport):
    """The way to the Front desk, for a Phone page, Stripe or a `session`."""

    def __init__(self, voicewell: Voicewell, session: OnItsGpu | None = None) -> None:
        self._voicewell = voicewell
        self._session = session

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        if self._voicewell.app is None or (self._session is not None and self._session.cut_off):
            raise httpx2.ConnectError("the Front desk can't be reached")
        answer = await httpx2.ASGITransport(self._voicewell.app).handle_async_request(request)
        await answer.aread()
        if self._session is not None and self._session.answers_to_lose:
            self._session.answers_to_lose -= 1
            raise httpx2.ReadTimeout("the Front desk's answer was lost")
        return answer


def on_an_evening[**Given](
    story: Callable[Concatenate[Evening, Given], Coroutine[Any, Any, None]],
) -> Callable[..., None]:
    """Makes a test of `story`, which plays on an Evening of its own whose Front desk has just opened."""

    def test(tmp_path: Path, *args: Given.args, **kwargs: Given.kwargs) -> None:
        async def told() -> None:
            asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(1))
            evening = Evening(tmp_path)
            await evening.opens()
            await story(evening, *args, **kwargs)
            await evening.closes()

        asyncio.run(told())

    functools.update_wrapper(test, story)
    takes = inspect.signature(story)
    _evening, *given = takes.parameters.values()
    folder = inspect.Parameter("tmp_path", inspect.Parameter.POSITIONAL_OR_KEYWORD)
    # What pytest reads to know what to hand it.
    test.__signature__ = takes.replace(parameters=[folder, *given])  # type: ignore[attr-defined]  # a function takes one
    return test


def google_account(name: str) -> GoogleAccount:
    return GoogleAccount(f"google-{name}", name, f"{name.lower()}@voicewell.test")


def a_key(seed: str) -> str:
    """A Host key, as a page makes one."""
    return b64encode(hashlib.sha256(seed.encode()).digest()).decode()


FIRST, SECOND = a_key("first"), a_key("second")


def at(minutes: int, seconds: int = 0) -> datetime:
    """So long after midnight as 2026 begins, when the clock starts."""
    return datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=minutes, seconds=seconds)


def amounts(said: str) -> list[str]:
    """Every amount of money in `said`."""
    return re.findall(r"-?\$\d+\.\d\d", said)


def a_receipt(ended_at: datetime, **figures: object) -> dict[str, object]:
    """The Receipt of a session that never translated, but for its other `figures`."""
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
    } | figures


# Signing in, and making a Group.


@on_an_evening
async def test_each_phone_signs_in_with_google_and_stays_so_until_that_phone_signs_out(v: Evening) -> None:
    phone, tablet = await v.signed_in("Enoch"), await v.signed_in("Enoch")
    made = await phone.makes("  독서 모임 ")
    await v.closes()
    await v.opens()
    signed_out = asks.SignedOut("voicewell-client")

    assert await phone.ask(asks.SIGN_OUT, asks.SignOut(phone.sign_in)) == signed_out

    assert await phone.ask(asks.SEE_ACCOUNT, asks.SeeAccount(phone.sign_in)) == signed_out
    assert await phone.ask(asks.START_SESSION, asks.StartSession(phone.sign_in, made.id, FIRST)) == signed_out
    assert await phone.refunds() == signed_out
    assert await phone.deletes_the_account() == signed_out
    # The other is signed in to the same Account.
    assert made.name == "독서 모임"
    assert (await tablet.account()).groups == (made,)
    assert v.runpod.gpus == []


@on_an_evening
async def test_a_group_shows_to_its_members_alone_and_only_they_start_its_sessions(v: Evening) -> None:
    host, stranger = await v.host("Enoch"), await v.host("Sam")

    assert (await host.account()).groups == (host.group,)
    assert (await stranger.account()).groups == (stranger.group,)
    for group in (host.group.id, GroupId(99)):
        assert await stranger.is_refused(asks.START_SESSION, asks.StartSession(stranger.sign_in, group, FIRST))
    await v.passes(minutes=5)
    assert v.runpod.gpus == []


# Starting a session, and following its start.


@on_an_evening
async def test_a_start_is_followed_until_the_session_answers_at_its_address(v: Evening) -> None:
    cheapest = Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")
    v.runpod.cards_offered = [
        A5000,
        Card("NVIDIA RTX 2000 Ada", Decimal("0.24"), 16, "NVIDIA"),
        cheapest,
        Card("NVIDIA RTX A2000", Decimal("0.12"), 12, "NVIDIA"),
        Card("AMD Radeon PRO W7800", Decimal("0.20"), 32, "AMD"),
    ]
    v.runpod.has_free = lambda card: card.name != "NVIDIA RTX 2000 Ada"
    host, guest = await v.host(), Page(v)
    hosts = await host.starts(FIRST)
    guests = replace(hosts, hosting=False)
    answers, v.cloudflare.serves = v.cloudflare.serves, lambda _name: False

    assert hosts == YourSession(True, hosts.guest_key, "Book club")
    await v.until(0, 5)
    assert await host.follows(FIRST) == OnItsWay(hosts, "renting", elapsed_seconds=5, expected_seconds=180)
    await v.until(1, 40)
    # The session has called in, but no Phone could reach it yet.
    assert await host.follows(FIRST) == OnItsWay(hosts, "setting_up", elapsed_seconds=100, expected_seconds=180)
    assert await guest.follows(hosts.guest_key) == OnItsWay(guests, "setting_up", 100, 180)
    v.cloudflare.serves = answers
    await v.until(1, 42)
    (gpu,) = v.runpod.gpus
    address = f"https://{gpu.name}.voicewell.test"
    assert await host.follows(FIRST) == Ready(hosts, address)
    assert await guest.follows(hosts.guest_key) == Ready(guests, address)
    # The cheapest of NVIDIA's Cards with 16 GB, a GPU free and a price no higher than $1 an hour.
    assert gpu.card == cheapest
    order = v.sessions[0].order
    assert (order.host_key, order.guest_key) == (FIRST, hosts.guest_key)
    assert gpu.settings["TUNNEL_TOKEN"] == v.cloudflare.tunnels[gpu.name]
    # RunPod stops it 2 hours on, and it ends itself first.
    assert gpu.stop_at == at(120)
    assert at(110) < order.end_by < at(119)

    # The next start is expected to take as long as this one did.
    other = await v.host("Sam")
    await other.starts(SECOND)
    following = await other.follows(SECOND)
    assert isinstance(following, OnItsWay)
    assert following.expected_seconds == 102


@on_an_evening
async def test_however_often_start_is_tapped_one_gpu_is_rented(v: Evening) -> None:
    host = await v.host()
    # Tapped twice at once on one Phone, and on a second Phone, which joins as a Guest.
    first, again, elsewhere = await asyncio.gather(host.starts(FIRST), host.starts(FIRST), host.starts(SECOND))
    assert first == again == YourSession(True, first.guest_key, "Book club")
    assert elsewhere == replace(first, hosting=False)
    # What an Invite link carries starts nothing.
    by_invite = asks.StartSession(host.sign_in, host.group.id, first.guest_key)
    assert await host.is_refused(asks.START_SESSION, by_invite)

    await v.passes(minutes=2)
    await host.ends(FIRST)
    await v.passes(minutes=2)
    # A page whose answer was lost asks once more, long after.
    assert await host.starts(FIRST) == first
    await v.passes(minutes=2)
    assert len(v.runpod.gpus) == 1
    assert v.runpod.still_rented == []


@pytest.mark.parametrize("lost_to", ["the network", "a restart"])
@on_an_evening
async def test_a_start_goes_on_though_runpods_answer_to_the_rental_is_lost(v: Evening, lost_to: str) -> None:
    host = await v.host()
    v.runpod.takes = lambda ask: 20 if ask == "rent" else 0
    if lost_to == "the network":
        v.runpod.trouble = lambda ask: Trouble.ANSWER_LOST if ask == "rent" else None
    hosts = await host.starts(FIRST)
    await v.until(0, 15)
    if lost_to == "a restart":
        await v.closes()
        await v.opens()
    await v.until(3)

    # RunPod rented it 10 s in, so it was ready at 1:40.
    assert await host.follows(FIRST) == Ready(hosts, f"https://{v.runpod.gpus[0].name}.voicewell.test")
    v.sessions[0].ends()
    await v.until(6)
    receipt = await host.receipt(FIRST)
    assert receipt is not None
    # From 0:10 to 3:00.
    assert (receipt["started_at"], receipt["total"]) == (at(0, 10), "$0.03")
    assert len(v.runpod.gpus) == 1
    assert v.runpod.still_rented == []


@pytest.mark.parametrize("why", ["none free", "refused", "RunPod out of reach", "no tunnel"])
@on_an_evening
async def test_a_start_that_gets_no_gpu_fails_costs_nothing_and_leaves_nothing(v: Evening, why: str) -> None:
    # Free all the same, but a hundredth of a cent over the $1 an hour that may be paid.
    too_dear = Card("NVIDIA RTX PRO 5000 Blackwell", Decimal("1.0001"), 48, "NVIDIA")
    v.runpod.cards_offered = [too_dear, A5000]
    host = await v.host()
    match why:
        case "none free":
            v.runpod.has_free = lambda card: card == too_dear
        case "refused":
            v.runpod.trouble = lambda ask: Trouble.REFUSED if ask == "rent" else None
        case "RunPod out of reach":
            v.runpod.trouble = lambda _ask: Trouble.NOT_REACHED
        case _:
            v.cloudflare.fails = lambda: True
    hosts = await host.starts(FIRST)
    await v.until(3)
    v.runpod.trouble, v.cloudflare.fails = lambda _ask: None, lambda: False

    assert isinstance(await host.follows(FIRST), StartFailed)
    assert isinstance(await Page(v).follows(hosts.guest_key), StartFailed)
    assert await host.receipt(FIRST) is None
    # Nothing is owed, so nothing stops a refund.
    refunded = await host.refunds()
    assert isinstance(refunded, asks.AccountShown)
    assert (refunded.credits, refunded.receipts) == ("$5.00", ())
    # Whatever is left is gone once it is sure that nothing was rented.
    await v.until(65)
    assert v.runpod.gpus == []
    assert v.cloudflare.tunnels == {}


@on_an_evening
async def test_a_start_needs_credits_for_10_minutes_on_the_cheapest_card_with_a_gpu_free(v: Evening) -> None:
    ada = Card("NVIDIA RTX 2000 Ada", Decimal("0.24"), 16, "NVIDIA")
    a4000 = Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")
    v.runpod.cards_offered = [A5000, a4000, ada]
    v.runpod.has_free = lambda card: card != ada
    # 10 minutes of the RTX 2000 Ada cost 4 cents, and Haiku's allowance 10 more. The A4000's cost 4.17, so 5.
    host = await v.host(gift="0.14")
    hosts = await host.starts(FIRST)
    await v.passes(seconds=1)

    refused = await host.follows(FIRST)
    assert isinstance(refused, StartFailed)
    # What it needs, then what the Host has, which is no Guest's business.
    assert amounts(refused.why) == ["$0.15", "$0.14"]
    guests = await Page(v).follows(hosts.guest_key)
    assert isinstance(guests, StartFailed)
    assert amounts(guests.why) == []
    await v.passes(minutes=3)
    assert (v.runpod.gpus, v.cloudflare.tunnels) == ([], {})

    v.owner_runs("gift", "enoch@voicewell.test", "0.01", "the cent short")
    await host.starts(SECOND)
    await v.passes(seconds=1)
    assert [gpu.card for gpu in v.runpod.gpus] == [a4000]


@on_an_evening
async def test_a_host_who_can_afford_no_session_keeps_no_one_else_out(v: Evening) -> None:
    payer, broke = await v.host("Enoch"), await v.host("Sam", gift="0.10")
    v.owner_runs("cap", "1")
    # As long as Cloudflare takes to make a tunnel, a start would hold the only place.
    v.cloudflare.takes = lambda: 5
    refused = await broke.starts(FIRST)
    assert (await payer.starts(SECOND)).hosting
    # Tapped again while all is busy, it is still told the reason it can do something about.
    third = a_key("third")
    await broke.starts(third)
    for key in (FIRST, third):
        told = await broke.follows(key)
        assert isinstance(told, StartFailed)
        # What a session would cost isn't known yet, only what Sam has.
        assert amounts(told.why) == ["$0.10"]
    assert await broke.starts(FIRST) == refused
    await v.passes(seconds=30)

    assert [gpu.settings["HOST_KEY"] for gpu in v.runpod.gpus] == [SECOND]
    assert [*v.cloudflare.tunnels] == [v.runpod.gpus[0].name]
    account = await broke.account()
    assert (account.credits, account.receipts) == ("$0.10", ())


@on_an_evening
async def test_a_start_not_ready_in_10_minutes_fails_is_paid_for_and_loses_its_gpu(v: Evening) -> None:
    host = await v.host()
    v.ready_in = NEVER
    await host.starts(FIRST)
    await v.until(4)
    await v.closes()
    await v.until(5, 10)
    await v.opens()

    await v.until(9, 59)
    assert isinstance(await host.follows(FIRST), OnItsWay)
    await v.until(10, 15)
    assert isinstance(await host.follows(FIRST), StartFailed)
    assert await host.receipt(FIRST) == a_receipt(
        at(10),
        start_up_minutes=10,
        start_up_cost="$0.10",
        session_minutes=0,
        session_cost="$0.00",
        total="$0.10",
        credits_before="$5.00",
        credits_after="$4.90",
    )
    assert v.runpod.still_rented == []
    assert v.cloudflare.tunnels == {}


@on_an_evening
async def test_a_session_that_got_ready_while_the_front_desk_was_down_is_not_cut_off_at_10_minutes(v: Evening) -> None:
    host = await v.host()
    v.ready_in = 180
    hosts = await host.starts(FIRST)
    await v.until(1)
    await v.closes()
    # Ready at 3:00, the session calls and calls, and no one answers.
    await v.until(10, 30)
    await v.opens()
    await v.until(10, 45)

    assert await host.follows(FIRST) == Ready(hosts, f"https://{v.runpod.gpus[0].name}.voicewell.test")
    await v.until(20)
    assert v.sessions[0].told_to_end_at is None
    assert len(v.runpod.still_rented) == 1


@on_an_evening
async def test_a_start_cancelled_while_its_gpu_is_still_being_rented_costs_nothing_and_ends_it(v: Evening) -> None:
    host = await v.host()
    v.runpod.takes = lambda ask: 20 if ask == "rent" else 0
    hosts = await host.starts(FIRST)
    await v.until(0, 12)
    # A page opened again finds its start, and cancels it.
    assert await host.follows(FIRST) == OnItsWay(hosts, "renting", elapsed_seconds=12, expected_seconds=180)
    await host.ends(FIRST)
    assert await host.follows(FIRST) == SessionOver(may_join=False)

    await v.until(1)
    assert len(v.runpod.gpus) == 1
    assert v.runpod.still_rented == []
    assert v.cloudflare.tunnels == {}
    account = await host.account()
    assert (account.credits, account.receipts) == ("$5.00", ())


@on_an_evening
async def test_a_cancelled_start_costs_the_minutes_begun_though_its_gpu_takes_long_to_end(v: Evening) -> None:
    host = await v.host()
    v.ready_in = NEVER
    await host.starts(FIRST)
    await v.until(2, 30)
    v.runpod.trouble = lambda _ask: Trouble.NOT_REACHED
    await host.ends(FIRST)
    # 3 minutes begun, all before it was ready.
    receipt = a_receipt(
        at(2, 30),
        start_up_minutes=3,
        start_up_cost="$0.03",
        session_minutes=0,
        session_cost="$0.00",
        total="$0.03",
        credits_before="$5.00",
        credits_after="$4.97",
    )
    assert await host.receipt(FIRST) == receipt

    await v.passes(minutes=5)
    await v.closes()
    await v.opens()
    await v.passes(minutes=5)
    assert len(v.runpod.still_rented) == 1
    # RunPod answers again, but leaves it out of its list for a minute more.
    v.runpod.trouble, v.runpod.shows = lambda _ask: None, lambda _gpu: None
    await v.passes(minutes=1)
    v.runpod.shows = lambda gpu: gpu
    await v.passes(minutes=1)
    assert v.runpod.still_rented == []
    assert v.cloudflare.tunnels == {}
    assert await host.receipt(FIRST) == receipt
    assert (await host.account()).credits == "$4.97"


@on_an_evening
async def test_our_code_goes_only_to_the_gpu_of_a_session_that_is_starting(v: Evening) -> None:
    host = await v.host()
    v.ready_in = 180
    await host.starts(FIRST)
    await v.until(1)
    secret = v.sessions[0].order.session_secret
    given = await v.fetches_the_code(secret)
    refused = [await v.fetches_the_code("made-up")]
    await v.until(4)
    refused.append(await v.fetches_the_code(secret))
    await host.ends(FIRST)
    await v.until(8)
    refused.append(await v.fetches_the_code(secret))

    with tarfile.open(fileobj=io.BytesIO(given.content)) as code:
        # What start.sh runs of it.
        assert {"pyproject.toml", "uv.lock", "src/voicewell/session/main.py"} <= {*code.getnames()}
    assert [(answer.status_code, answer.content) for answer in refused] == [(401, b"")] * 3


# Inviting others.


@on_an_evening
async def test_an_invite_lets_a_guest_in_and_into_the_group_and_gives_no_power_over_the_session(v: Evening) -> None:
    host = await v.host()
    key = (await host.starts(FIRST)).guest_key
    guest, late, too_late = await v.signed_in("Sam"), await v.signed_in("Ann"), await v.signed_in("Bob")
    await v.until(1)
    assert isinstance(await guest.joins(key), asks.MembershipRefused)
    await v.until(2)

    await guest.ends(key)
    assert await guest.receipt(key) is None
    assert isinstance(await guest.joins("made-up"), asks.MembershipRefused)
    # The Host key is the Host's alone, and no way for others in.
    assert isinstance(await guest.joins(FIRST), asks.MembershipRefused)
    assert (await guest.account()).groups == ()
    assert await guest.joins(key) == await guest.joins(key) == asks.BecameAMember(host.group)
    assert (await guest.account()).groups == (await host.account()).groups == (host.group,)
    assert await guest.follows("made-up") == SessionOver(may_join=False)

    await v.until(10)
    assert isinstance(await guest.follows(key), Ready)
    await host.ends(FIRST)
    # For half an hour after, whoever opens the link is told it just ended, and can still join the Group.
    await v.until(39, 59)
    assert await late.follows(key) == SessionOver(may_join=True)
    assert await host.follows(FIRST) == SessionOver(may_join=False)
    assert await late.joins(key) == asks.BecameAMember(host.group)
    await v.until(40, 30)
    assert await too_late.follows(key) == SessionOver(may_join=False)
    assert isinstance(await too_late.joins(key), asks.MembershipRefused)
    assert await late.receipt(key) is None


# Being in a session, ending it, and what it costs.


@on_an_evening
async def test_a_host_pays_for_each_minute_begun_and_all_of_haiku_once_until_the_end(v: Evening) -> None:
    host = await v.host()
    v.ready_in = 210
    await host.starts(FIRST)
    await v.until(5)
    (session,) = v.sessions
    # 10 cents read and 10 cents written.
    session.haiku = HaikuUse(HAIKU, 1_000_000, 200_000)
    await v.until(7, 5)
    # The 8th minute has begun.
    assert (await host.account()).credits == "$4.72"
    # An older call arrives late, with fewer tokens.
    await session.front_desk.call_in(SessionNow(HaikuUse(HAIKU, 10, 10), None))
    assert (await host.account()).credits == "$4.72"

    # It ends at 11:55, on a road that is down until 13:05, in its 14th minute.
    await v.until(11, 52)
    session.cut_off = True
    await v.until(11, 55)
    session.haiku = HaikuUse(HAIKU, 3_000_000, 600_000)
    session.ends()
    await v.until(13, 5)
    assert (await host.account()).credits == "$4.67"
    assert await host.receipt(FIRST) is None
    # Its last report is made twice, as the first answer is lost.
    session.cut_off, session.answers_to_lose = False, 1
    await v.until(13, 10)

    # Ready at 3:30, in the 4th minute, and over in the 12th. Haiku read 3 million tokens for 30 cents and wrote
    # 600,000 for 30.
    receipt = a_receipt(
        at(11, 55),
        start_up_minutes=4,
        start_up_cost="$0.04",
        session_minutes=8,
        session_cost="$0.08",
        input_tokens=3_000_000,
        output_tokens=600_000,
        translation_cost="$0.60",
        total="$0.72",
        credits_before="$5.00",
        credits_after="$4.28",
    )
    assert await host.receipt(FIRST) == receipt
    await v.until(30)
    account = await host.account()
    assert (account.credits, [asdict(shown) for shown in account.receipts]) == ("$4.28", [receipt])
    assert v.runpod.still_rented == []
    assert v.cloudflare.tunnels == {}
    owners = v.owner_runs("receipts", "enoch@voicewell.test")
    assert amounts(owners) == ["$0.60", "$0.04", "$0.08", "$0.10", "$0.50", "$0.60", "$0.72", "$5.00", "$4.28"]
    assert "3,000,000" in owners and "600,000" in owners


@on_an_evening
async def test_a_tapped_end_stops_the_bill_at_once_and_leaves_time_to_save_voices_across_a_restart(v: Evening) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(5, 4)
    (session,) = v.sessions
    session.last_voice, session.hangs = ANN, True

    await host.ends(FIRST)
    assert await host.follows(FIRST) == SessionOver(may_join=False)
    await v.closes()
    await v.until(8, 5)
    await v.opens()
    await v.until(8, 15)
    # The Group's next session is a new one, which outlives the last one's GPU.
    assert (await host.starts(SECOND)).hosting
    await v.until(8, 35)

    # Told at its next call, it says it ended, and saves the voice named last.
    assert session.told_to_end_at == at(8, 10)
    assert v.owner_runs("voices") == "Group 1, Book club: Ann\n"
    assert len(v.runpod.still_rented) == 2
    receipt = a_receipt(
        at(5, 4),
        start_up_minutes=2,
        start_up_cost="$0.02",
        session_minutes=4,
        session_cost="$0.04",
        total="$0.06",
        credits_before="$5.00",
        credits_after="$4.94",
    )
    assert await host.receipt(FIRST) == receipt
    # Half a minute after it was told, its GPU goes, though something on it still runs.
    await v.until(8, 41)
    assert [gpu.settings["HOST_KEY"] for gpu in v.runpod.still_rented] == [SECOND]
    assert [*v.cloudflare.tunnels] == [v.runpod.gpus[1].name]
    await v.until(12)
    assert isinstance(await host.follows(SECOND), Ready)
    assert await host.receipt(FIRST) == receipt


@pytest.mark.parametrize("ended_by", ["its Host", "the owner"])
@on_an_evening
async def test_a_session_that_never_says_it_ended_is_paid_for_until_it_was_asked_to(v: Evening, ended_by: str) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(5, 5)
    v.sessions[0].cut_off = True
    await v.until(5, 30)
    if ended_by == "its Host":
        await host.ends(FIRST)
    else:
        v.owner_runs("end", "1")
    await v.until(6, 15)
    # It has a minute to call and hear so.
    assert len(v.runpod.still_rented) == 1
    await v.until(7)

    receipt = await host.receipt(FIRST)
    assert receipt is not None
    assert (receipt["ended_at"], receipt["total"], receipt["credits_after"]) == (at(5, 30), "$0.06", "$4.94")
    assert v.runpod.still_rented == []


@pytest.mark.parametrize("noticed_by", ["the Front desk", "its Host"])
@on_an_evening
async def test_a_session_whose_gpu_went_is_paid_for_until_last_seen(v: Evening, noticed_by: str) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(5, 5)
    v.runpod.exits(v.runpod.gpus[0])
    if noticed_by == "its Host":
        await v.until(6, 30)
        await host.ends(FIRST)
    await v.until(9)

    # It last called at 5:00.
    receipt = await host.receipt(FIRST)
    assert receipt is not None
    assert (receipt["ended_at"], receipt["total"], receipt["credits_after"]) == (at(5), "$0.05", "$4.95")
    assert (await host.account()).credits == "$4.95"
    await v.until(12)
    assert v.cloudflare.tunnels == {}
    assert (await host.starts(SECOND)).hosting


@on_an_evening
async def test_a_gpu_runpod_stopped_at_2_hours_still_bills_so_it_is_ended(v: Evening) -> None:
    host = await v.host()
    v.ready_in = 85
    # It should have ended itself by now.
    await host.starts(FIRST)
    await v.until(120, 30)
    assert len(v.runpod.still_rented) == 1
    await v.until(125)

    assert v.runpod.still_rented == []
    receipt = await host.receipt(FIRST)
    assert receipt is not None
    # It last called at 1:59:55.
    assert receipt["total"] == "$1.20"


@on_an_evening
async def test_no_live_session_is_ended_for_what_runpod_or_a_lost_call_makes_it_seem(v: Evening) -> None:
    host = await v.host()
    hosts = await host.starts(FIRST)
    await v.until(2)
    # RunPod leaves it out of its list, though it calls.
    v.runpod.shows = lambda _gpu: None
    await v.until(6)
    # Its calls are lost, and RunPod says for over a minute that it stopped.
    v.sessions[0].cut_off, v.runpod.shows = True, lambda gpu: replace(gpu, state=GpuState.STOPPED)
    await v.until(8, 30)
    v.runpod.shows = lambda gpu: gpu
    await v.until(10)
    # RunPod is out of reach.
    v.sessions[0].cut_off, v.runpod.trouble = False, lambda _ask: Trouble.NOT_REACHED
    await v.until(19, 30)

    assert await host.follows(FIRST) == Ready(hosts, f"https://{v.runpod.gpus[0].name}.voicewell.test")
    assert v.sessions[0].told_to_end_at is None
    assert len(v.runpod.still_rented) == len(v.runpod.gpus) == 1
    # The 20th minute has begun.
    assert (await host.account()).credits == "$4.80"


@on_an_evening
async def test_two_groups_sessions_run_side_by_side_and_on_across_a_restart_each_paid_by_its_host(v: Evening) -> None:
    enoch, sam = await v.host("Enoch"), await v.host("Sam")
    await enoch.starts(FIRST)
    await v.until(2)
    await sam.starts(SECOND)
    await v.until(5, 5)
    await v.closes()
    await v.until(6, 5)
    await v.opens()
    await v.until(7, 5)

    ways_in = [await enoch.follows(FIRST), await sam.follows(SECOND)]
    assert [isinstance(way, Ready) and way.address for way in ways_in] == [
        f"https://{gpu.name}.voicewell.test" for gpu in v.runpod.gpus
    ]
    v.sessions[1].ends()
    await v.until(9, 5)
    # Enoch's is in its 10th minute. Sam's lasted 5:05.
    assert [(await page.account()).credits for page in (enoch, sam)] == ["$4.90", "$4.94"]
    assert [gpu.settings["HOST_KEY"] for gpu in v.runpod.still_rented] == [FIRST]


@on_an_evening
async def test_a_host_running_out_of_credits_is_warned_may_add_some_and_is_ended_with_none_left(v: Evening) -> None:
    host = await v.host(gift="0.20")
    await host.starts(FIRST)
    lows = []
    await v.until(13, 59)
    (session,) = v.sessions
    lows.append(session.orders)
    # The 15th minute leaves 5 cents, so 5 minutes.
    await v.until(14, 5)
    lows.append(session.orders)
    v.owner_runs("gift", "enoch@voicewell.test", "0.05", "to carry on")
    # The 19th leaves 6 cents, and the 20th 5.
    for moment in (14, 15), (18, 59), (19, 5):
        await v.until(*moment)
        lows.append(session.orders)
    # The 25th leaves none for a 26th.
    await v.until(23, 59)
    assert session.told_to_end_at is None
    await v.until(24, 5)

    assert lows == [Orders(credits_low=low, end=False) for low in (False, True, False, False, True)]
    assert session.told_to_end_at == at(24)
    assert await host.receipt(FIRST) == a_receipt(
        at(24),
        start_up_minutes=2,
        start_up_cost="$0.02",
        session_minutes=22,
        session_cost="$0.22",
        total="$0.24",
        credits_before="$0.20",
        credits_after="$0.01",
        out_of_credits=True,
    )


@on_an_evening
async def test_haikus_last_minute_may_take_credits_below_nothing_which_the_next_purchase_covers(v: Evening) -> None:
    host = await v.host(gift="0.20")
    await host.starts(FIRST)
    await v.until(1, 55)
    # 10 cents read and 15 written, with 2 minutes at a cent each.
    v.sessions[0].haiku = HaikuUse(HAIKU, 1_000_000, 300_000)
    await v.until(3)
    assert v.sessions[0].told_to_end_at == at(2)
    assert (await host.account()).credits == "-$0.07"

    # $10.00 less Stripe's 59 cents and the Cut of 94 is $8.47.
    await v.told_by_stripe(*v.stripe.pay(await host.opens_checkout(1), fee_cents=59))
    account = await host.account()
    assert (account.credits, account.refundable) == ("$8.40", "$8.40")


# Voices a Group remembers.


@on_an_evening
async def test_a_groups_voices_reach_its_own_sessions_alone_and_are_kept_until_the_last_moment(v: Evening) -> None:
    enoch, sam = await v.host("Enoch"), await v.host("Sam")
    await enoch.starts(FIRST)
    await sam.starts(SECOND)
    await v.until(2)
    ours, theirs = v.sessions
    assert await ours.front_desk.voices() == ()
    assert await ours.front_desk.keep_voice(BOB) == BOB
    assert await theirs.front_desk.voices() == ()
    assert await theirs.front_desk.forget_voice("bob") == VoiceForgotten()
    # Named just before the end, and saved as the session leaves.
    ours.last_voice = ANN
    ours.ends()
    await v.until(5)
    # Its GPU is gone, so what it was given opens nothing any more.
    assert await ours.front_desk.voices() is None
    assert await ours.front_desk.keep_voice(replace(BOB, name="Rob")) is None
    third = a_key("third")
    await enoch.starts(third)
    await v.until(7)

    assert await v.sessions[2].front_desk.voices() == (ANN, BOB)
    assert v.owner_runs("voices") == "Group 1, Book club: Ann, Bob\nGroup 2, Book club: no voices\n"


@on_an_evening
async def test_the_newest_change_to_a_voice_stands_whoever_made_it(v: Evening) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(2)
    session = v.sessions[0].front_desk
    await session.keep_voice(ANN)
    await session.keep_voice(BOB)

    # Renamed twice quickly, the first answer being lost.
    v.sessions[0].answers_to_lose = 1
    assert await session.keep_voice(replace(ANN, name="Anna")) is None
    assert await session.keep_voice(replace(ANN, name="Annie")) == replace(ANN, name="Annie")
    # Renamed in the Group's next session, while this one is still leaving.
    elsewhere = FrontDeskOverTheWeb(v.sessions[0].order, lambda: Line(v))
    await elsewhere.voices()
    rob = replace(BOB, name="Rob")
    assert await elsewhere.keep_voice(rob) == rob
    assert await session.keep_voice(replace(BOB, name="Bobby")) == rob
    # Forgotten by the owner for good.
    v.owner_runs("forget", "1", "Annie")
    assert await session.keep_voice(replace(ANN, name="Anne")) == VoiceForgotten()
    assert await session.voices() == (rob,)


# Buying Credits.


async def buys(v: Evening, page: Page, offer: int, fee_cents: int) -> None:
    """Buys the offer numbered `offer`, of which Stripe takes `fee_cents`."""
    assert await v.told_by_stripe(*v.stripe.pay(await page.opens_checkout(offer), fee_cents)) == 200


@on_an_evening
async def test_buying_adds_what_is_left_after_stripes_real_fee_and_the_cut_once_per_payment(v: Evening) -> None:
    page = await v.signed_in("Sam")
    # Of $10, Stripe's 2.9% and 30 cents are 59 cents, and the Cut is 94.1 of the 941 left. Half a cent of a fee goes to
    # Stripe, and of the Cut to the buyer.
    assert (await page.account()).buy_offers == (
        BuyOffer("$5", "$4.10"),
        BuyOffer("$10", "$8.47"),
        BuyOffer("$20", "$17.21"),
        BuyOffer("$50", "$43.43"),
    )
    address = await page.opens_checkout(1)
    assert [cents for _account, cents in v.stripe.checkouts.values()] == [1000]
    for no_offer in (4, -1):
        assert await page.is_refused(asks.BUY, asks.Buy(page.sign_in, no_offer))
    assert len(v.stripe.checkouts) == 1

    # A foreign card: Stripe takes 74 cents, and the Cut is 93 of the 926 left.
    body, signature = v.stripe.pay(address, fee_cents=74)
    await v.told_by_stripe(body, {name: "made up" for name in signature})
    assert (await page.account()).credits == "$0.00"
    # Stripe tells of it twice.
    assert [await v.told_by_stripe(body, signature) for _ in range(2)] == [200, 200]
    account = await page.account()
    assert (account.credits, account.refundable) == ("$8.33", "$8.33")


@on_an_evening
async def test_while_stripe_takes_test_cards_only_the_owner_may_buy(v: Evening) -> None:
    v.stripe.test_mode = True
    stranger, owner = await v.signed_in("Sam"), await v.signed_in("Owner")

    assert (await stranger.account()).buy_offers == ()
    assert await stranger.is_refused(asks.BUY, asks.Buy(stranger.sign_in, 1))
    assert v.stripe.checkouts == {}
    assert len((await owner.account()).buy_offers) == 4
    await owner.opens_checkout(1)


# Being refunded.


@on_an_evening
async def test_a_refund_returns_the_unspent_bought_credits_newest_purchase_first_and_no_gift(v: Evening) -> None:
    host = await v.host(gift="0.20")
    # $8.47, then $4.10.
    await buys(v, host, 1, fee_cents=59)
    await buys(v, host, 0, fee_cents=45)
    await host.starts(FIRST)
    await v.until(20)
    assert await host.refunds() == asks.EndSessionFirst()
    assert await host.deletes_the_account() == asks.EndSessionFirst()
    await v.until(30)
    # 30 minutes at a cent each: the Gift's 20 cents, then 10 of the older purchase.
    v.sessions[0].ends()
    await v.passes(minutes=1)
    assert v.stripe.refunds == {}
    v.owner_runs("gift", "enoch@voicewell.test", "1", "another")

    assert (await host.account()).refundable == "$12.47"
    refunded = await host.refunds()
    await v.passes(minutes=1)
    assert v.stripe.refunds == {"pi_2": [410], "pi_1": [837]}
    assert isinstance(refunded, asks.AccountShown)
    assert (refunded.credits, refunded.refundable, refunded.refunded) == ("$1.00", None, "$12.47")
    assert await host.refunds() == refunded
    await v.passes(minutes=61)
    assert v.stripe.refunds == {"pi_2": [410], "pi_1": [837]}


@on_an_evening
async def test_what_a_session_gives_back_goes_to_bought_credits_first_then_gifts(v: Evening) -> None:
    host = await v.host(gift="0.20")
    await buys(v, host, 1, fee_cents=59)
    await host.starts(FIRST)
    await v.until(18, 25)
    v.sessions[0].cut_off = True
    await v.until(18, 30)
    v.sessions[0].ends()
    await v.until(21, 30)
    # 22 minutes: the Gift, and 2 cents bought.
    account = await host.account()
    assert (account.credits, account.refundable) == ("$8.45", "$8.45")
    # It ended in its 19th.
    v.sessions[0].cut_off = False
    await v.until(21, 35)
    account = await host.account()
    assert (account.credits, account.refundable) == ("$8.48", "$8.47")
    assert amounts(v.owner_runs("accounts")) == ["$8.48", "$0.01"]


@pytest.mark.parametrize("failing", ["never reached", "made, but its answer lost"])
@pytest.mark.parametrize("asked", ["a refund", "a deletion"])
@on_an_evening
async def test_money_asked_back_is_refunded_exactly_once_though_stripe_fails(
    v: Evening, failing: str, asked: str
) -> None:
    page = await v.signed_in("Sam")
    await buys(v, page, 1, fee_cents=59)
    v.stripe.unreachable = failing == "never reached"
    v.stripe.loses_answers = not v.stripe.unreachable
    if asked == "a refund":
        account = await page.refunds()
        assert isinstance(account, asks.AccountShown)
        assert (account.credits, account.refunded) == ("$0.00", "$8.47")
    else:
        assert await page.deletes_the_account() == asks.SignedOut("voicewell-client")
    await v.passes(seconds=1)
    # The owner sees whose it is and what waits on Stripe, by the payment, until it is made.
    whose, waits = v.owner_runs("accounts").splitlines()
    assert ("sam@voicewell.test" in whose) == (asked == "a refund")
    assert amounts(waits) == ["$8.47"] and "pi_1" in waits

    await v.closes()
    await v.opens()
    await v.passes(minutes=61)
    v.stripe.unreachable = v.stripe.loses_answers = False
    await v.passes(minutes=61)
    assert v.stripe.refunds == {"pi_1": [847]}
    assert v.owner_runs("accounts").splitlines() == [whose]


# Deleting the Account.


@on_an_evening
async def test_deleting_an_account_refunds_it_and_leaves_nothing_of_it_to_whoever_signs_in_next(v: Evening) -> None:
    guest, host = await v.signed_in("Ann"), await v.host("Enoch")
    shared, alone = host.group, await host.makes("Family")
    await buys(v, host, 1, fee_cents=59)
    paid_late = await host.opens_checkout(0)
    invite = (await host.starts(FIRST)).guest_key
    await v.until(2)
    assert await guest.joins(invite) == asks.BecameAMember(shared)
    await v.sessions[0].front_desk.keep_voice(BOB)
    v.sessions[0].ends()
    await v.until(4)
    # A session for the Group of nobody else is still saving a voice as its Host goes.
    host.group = alone
    await host.starts(SECOND)
    await v.until(6)
    await v.sessions[1].front_desk.keep_voice(ANN)
    v.sessions[1].ends()
    await v.passes(seconds=1)

    assert await host.deletes_the_account() == asks.SignedOut("voicewell-client")
    assert await host.ask(asks.SEE_ACCOUNT, asks.SeeAccount(host.sign_in)) == asks.SignedOut("voicewell-client")
    assert await v.sessions[1].front_desk.keep_voice(replace(ANN, name="Anna")) == VoiceForgotten()
    # What is paid on a page opened before is refunded too, all that it bought.
    await v.told_by_stripe(*v.stripe.pay(paid_late, fee_cents=45))
    await v.passes(minutes=1)
    # 4 minutes were paid from the Gift.
    assert v.stripe.refunds == {"pi_1": [847], "pi_2": [410]}
    # The Group with another Member stays, with its voices.
    assert (await guest.account()).groups == (shared,)

    for name in ("Sam", "Enoch"):
        newcomer = await v.signed_in(name)
        account = await newcomer.account()
        assert (account.groups, account.credits, account.refundable, account.receipts) == ((), "$0.00", None, ())
        await newcomer.makes("Family")
    assert v.owner_runs("voices") == (
        "Group 1, Book club: Bob\nGroup 3, Family: no voices\nGroup 4, Family: no voices\n"
    )
    # The money stays on the owner's books, as no one's.
    assert "enoch" not in v.owner_runs("accounts").splitlines()[-1]
    assert amounts(v.owner_runs("accounts").splitlines()[-1]) == ["$4.96", "$4.96"]


# Looking after Voicewell, as its owner.


@on_an_evening
async def test_the_owner_gives_gifts_and_takes_back_what_is_unspent(v: Evening) -> None:
    page = await v.signed_in("Sam")
    await v.signed_in("Enoch")
    assert amounts(v.owner_runs("gift", "sam@voicewell.test", "$5", "for testing")) == ["$5.00", "$5.00"]
    v.owner_runs("gift", "sam@voicewell.test", "0.25", "a", "little", "more")
    # Each Account's Credits, then how much of them is Gifts.
    assert [amounts(line) for line in v.owner_runs("accounts").splitlines()] == [["$5.25"] * 2, ["$0.00"] * 2]
    assert (await page.account()).credits == "$5.25"
    assert (await page.account()).refundable is None

    # What was taken, then what is left.
    assert amounts(v.owner_runs("take-back", "sam@voicewell.test", "2", "too much")) == ["$2.00", "$3.25"]
    assert amounts(v.owner_runs("take-back", "sam@voicewell.test", "8", "by mistake")) == ["$3.25", "$0.00"]
    for amount in ("-1", "0.001", "nan"):
        with pytest.raises(SystemExit):
            v.owner_runs("gift", "sam@voicewell.test", amount, "no such amount")
    assert (await page.account()).credits == "$0.00"


@on_an_evening
async def test_the_owner_sees_and_ends_sessions_and_sets_how_many_there_may_be(v: Evening) -> None:
    enoch, sam = await v.host("Enoch"), await v.host("Sam")
    v.owner_runs("cap", "1")
    await enoch.starts(FIRST)
    start = asks.StartSession(sam.sign_in, sam.group.id, SECOND)
    assert await sam.ask(asks.START_SESSION, start) == AllRoomsBusy()
    v.owner_runs("cap", "2")
    assert (await sam.starts(SECOND)).hosting
    await v.until(3)

    cap, first, second = v.owner_runs("sessions").splitlines()
    assert "2" in cap
    assert "Session 1" in first and "enoch@voicewell.test" in first
    assert "Session 2" in second and "sam@voicewell.test" in second
    v.owner_runs("end", "2")
    assert v.owner_runs("sessions").splitlines() == [cap, first]
    await v.until(3, 15)
    # Its Phones hear so at its next call.
    assert v.sessions[1].told_to_end_at == at(3, 10)
    assert v.sessions[0].told_to_end_at is None
    assert (await sam.account()).credits == "$4.97"
    with pytest.raises(SystemExit):
        v.owner_runs("end", "2")


@on_an_evening
async def test_the_owner_can_read_why_a_start_crashed_after_runpod_deleted_its_gpu(v: Evening) -> None:
    host = await v.host()
    v.ready_in = NEVER
    await host.starts(FIRST)
    await v.until(1, 30)
    v.runpod.exits(v.runpod.gpus[0])
    await v.until(5)
    assert isinstance(await host.follows(FIRST), StartFailed)
    v.ready_in = 90
    await host.starts(SECOND)
    await v.until(6, 15)
    assert "gpu-2 is up" in v.owner_runs("log")
    await v.until(8)
    assert isinstance(await host.follows(SECOND), Ready)

    # A session that got ready keeps none.
    assert "gpu-1 is up" in v.owner_runs("log")
    assert "gpu-1 is up" in v.owner_runs("log", "1")
    with pytest.raises(SystemExit):
        v.owner_runs("log", "2")


@on_an_evening
async def test_what_no_session_has_is_swept_up_within_the_hour_and_nothing_else_is(v: Evening) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(5)
    for name in (f"{SESSIONS}lost", "voicewell-benchmark-1", "the owner's own"):
        await v.runpod.rent(name, A5000, "", {}, at(600))
    await v.cloudflare.make_tunnel(f"{SESSIONS}lost")
    # RunPod leaves out the live session's as the sweep comes.
    v.runpod.shows = lambda gpu: None if gpu.gpu == "gpu-1" else gpu
    await v.until(61)
    session = v.runpod.gpus[0].name

    assert [gpu.name for gpu in v.runpod.still_rented] == [session, "voicewell-benchmark-1", "the owner's own"]
    assert [*v.cloudflare.tunnels] == [session]
    # A tunnel Cloudflare fails to remove goes at the next sweep.
    v.cloudflare.fails = lambda: True
    v.sessions[0].ends()
    await v.until(70)
    assert [*v.cloudflare.tunnels] == [session]
    v.cloudflare.fails = lambda: False
    await v.until(121)
    assert v.cloudflare.tunnels == {}


@on_an_evening
async def test_a_lost_disk_loses_at_most_a_minute_and_a_copy_that_cant_be_made_stops_nothing(
    v: Evening, tmp_path_factory: pytest.TempPathFactory
) -> None:
    v.shelf.unreachable = True
    host = await v.host()
    await buys(v, host, 1, fee_cents=59)
    await host.starts(FIRST)
    await v.until(3)
    v.sessions[0].ends()
    # The last change is long past, and its copy failed, but is tried until it is made.
    for minutes in (10, 12):
        await v.until(minutes)
        await a_copy_begun_is_made()
    assert v.shelf.files == {}
    v.shelf.unreachable = False
    await v.until(13)
    await a_copy_begun_is_made()
    await v.closes()

    v.outside = replace(v.outside, disk=tmp_path_factory.mktemp("new-disk"))
    # Without its copy it would start empty, and then copy that over the only one there is.
    v.shelf.unreachable = True
    with pytest.raises(ConnectionError):
        await v.opens()
    v.shelf.unreachable = False
    await v.opens()
    account = await host.account()
    assert (account.credits, account.refundable) == ("$13.44", "$8.47")
    assert [receipt.total for receipt in account.receipts] == ["$0.03"]


@on_an_evening
async def test_what_was_under_way_as_the_disk_was_lost_still_comes_to_its_end(
    v: Evening, tmp_path_factory: pytest.TempPathFactory
) -> None:
    enoch, sam, ann = await v.host("Enoch"), await v.host("Sam"), await v.host("Ann", gift="0.01")
    await buys(v, ann, 1, fee_cents=59)
    await enoch.starts(FIRST)
    await v.until(5)
    await a_copy_begun_is_made()
    last_copy = dict(v.shelf.files)
    # Begun since: a session, and a refund that Stripe made.
    await sam.starts(SECOND)
    await ann.refunds()
    await v.until(5, 30)
    assert (len(v.runpod.still_rented), v.stripe.refunds) == (2, {"pi_1": [847]})
    await v.closes()
    await a_copy_begun_is_made()
    v.shelf.files = last_copy
    v.outside = replace(v.outside, disk=tmp_path_factory.mktemp("new-disk"))
    await v.until(7)
    await v.opens()
    await v.until(8)

    # The session the copy knows runs on, and is paid for as if nothing had happened.
    assert isinstance(await enoch.follows(FIRST), Ready)
    # The other is over: its Host pays nothing, and no GPU or tunnel of it is left.
    assert await sam.follows(SECOND) == SessionOver(may_join=False)
    assert (await sam.account()).credits == "$5.00"
    assert [gpu.settings["HOST_KEY"] for gpu in v.runpod.still_rented] == [FIRST]
    assert [*v.cloudflare.tunnels] == [v.runpod.gpus[0].name]
    v.sessions[0].ends()
    await v.until(11)
    receipt = await enoch.receipt(FIRST)
    assert receipt is not None and (receipt["ended_at"], receipt["total"]) == (at(8), "$0.08")
    assert (v.runpod.still_rented, v.cloudflare.tunnels) == ([], {})
    # Asked again, the refund is not made twice.
    again = await ann.refunds()
    await v.passes(minutes=1)
    assert isinstance(again, asks.AccountShown) and again.credits == "$0.01"
    assert v.stripe.refunds == {"pi_1": [847]}


async def a_copy_begun_is_made() -> None:
    """Waits out the one thread that copies are made on, which the clock doesn't wait for."""
    await asyncio.to_thread(lambda: None)


def test_scripts_gpus_ends_any_gpu_but_a_live_sessions() -> None:
    clock = SteppedClock()
    runpod = FakeRunPod(clock, [A5000])

    def run(*words: str) -> str:
        return asyncio.run(gpus_command(words, runpod, clock))

    for name, stops_at in ((f"{SESSIONS}1", 120), (f"{SESSIONS}2", 60), ("voicewell-benchmark-1", 120)):
        asyncio.run(runpod.rent(name, A5000, "", {}, at(stops_at)))
    asyncio.run(clock.sleep(90 * 60))

    live, stopped, benchmark = run("list").splitlines()
    assert f"{SESSIONS}1: running" in live and "$0.60" in live and "1 h 30 min" in live
    assert "stopped" in stopped
    assert "running" in benchmark
    # Its Host would get no Ending, and no Receipt.
    with pytest.raises(SystemExit):
        run("end", f"{SESSIONS}1")
    # One RunPod only stopped bills on.
    run("end", f"{SESSIONS}2")
    run("end", "voicewell-benchmark-1")
    run("end", "no-such-gpu")
    assert [gpu.name for gpu in runpod.still_rented] == [f"{SESSIONS}1"]


# What Voicewell says to the suppliers it pays, or is paid through, over made-up answers of theirs.


class Suppliers:
    """RunPod, Cloudflare, Stripe and Google at their own addresses on the web, answering as their documentation says."""

    def __init__(self) -> None:
        # Every ask that spends or moves something, in order, by its method and address, with what it sent.
        self.asked: list[tuple[str, Any]] = []
        # What RunPod answers each rental: its status and body, by the Card's name.
        self.rents: dict[str, tuple[int, Any]] = {}
        # RunPod's GPUs, Cloudflare's tunnels and addresses, and Stripe's refunds, each as they list them.
        self.gpus: list[dict[str, Any]] = [
            {"id": "other", "name": "the owner's own", "status": "ERROR", "gpu": {"id": "NVIDIA A40"}} | COSTS,
            {"id": "cpu", "name": "no GPU at all", "status": "RUNNING"} | COSTS,
        ]
        self.tunnels: dict[str, dict[str, Any]] = {}
        self.records: dict[str, dict[str, Any]] = {}
        self.refunds: list[dict[str, Any]] = []
        self.loses_the_next_refunds_answer = False
        self.google_fails = False
        # Whether the session's program answers behind its tunnel.
        self.session_serves = False

    async def answer(self, request: httpx2.Request) -> httpx2.Response:
        body = (await request.aread()).decode()
        sent = json.loads(body) if body.startswith("{") else dict(parse_qsl(body))
        asked = f"{request.method} {request.url.host}{request.url.path}"
        if request.method != "GET":
            self.asked.append((asked, sent))
        status, answered = self._answered(asked, sent, request)
        return httpx2.Response(status, json=answered, request=request)

    def _answered(self, asked: str, sent: Any, request: httpx2.Request) -> tuple[int, Any]:
        method, _, address = asked.partition(" ")
        last = address.rpartition("/")[2]
        match method, address.removeprefix(CLOUDFLARE):
            case "GET", "oauth2.googleapis.com/tokeninfo" if self.google_fails:
                return 503, {}
            case "GET", "oauth2.googleapis.com/tokeninfo":
                token = request.url.params["id_token"]
                said = {"iss": "https://accounts.google.com", "sub": "1", "email": "sam@voicewell.test"}
                return 200, said | {"aud": token, "email_verified": "true", "name": "Sam"}
            case "GET", "api.runpod.io/v2/catalog/gpus":
                return 200, {"gpus": CATALOG}
            case "POST", "api.runpod.io/v2/pods":
                status, answered = self.rents[sent["gpu"]["id"]]
                if status != 400:
                    gpu = {"id": "pod-1", "name": sent["name"], "status": "RUNNING", "gpu": sent["gpu"]}
                    self.gpus.append(gpu | COSTS)
                return status, answered
            case "GET", "api.runpod.io/v2/pods":
                return 200, {"pods": self.gpus}
            case "DELETE", _ if address.startswith("api.runpod.io/v2/pods/"):
                self.gpus = [gpu for gpu in self.gpus if gpu["id"] != last]
                return 200, {}
            case "GET", "/zones":
                return 200, {"result": [{"id": "zone", "account": {"id": "account"}}]}
            case "POST", "/accounts/account/cfd_tunnel":
                self.tunnels["tunnel-1"] = {"id": "tunnel-1", "name": sent["name"], "connected": True}
                return 200, {"result": self.tunnels["tunnel-1"]}
            case "PUT", "/accounts/account/cfd_tunnel/tunnel-1/configurations":
                self.tunnels["tunnel-1"]["ingress"] = sent["config"]["ingress"]
                return 200, {"result": {}}
            case "GET", "/accounts/account/cfd_tunnel/tunnel-1/token":
                return 200, {"result": "the tunnel's token"}
            case "GET", "/accounts/account/cfd_tunnel":
                return 200, {"result": [*self.tunnels.values()]}
            case "POST", "/zones/zone/dns_records":
                self.records["record-1"] = {"id": "record-1"} | sent
                return 200, {"result": self.records["record-1"]}
            case "GET", "/zones/zone/dns_records":
                return 200, {"result": [*self.records.values()]}
            case "DELETE", "/zones/zone/dns_records/record-1":
                return 200, {"result": self.records.pop("record-1")}
            case "DELETE", "/accounts/account/cfd_tunnel/tunnel-1/connections":
                self.tunnels["tunnel-1"]["connected"] = False
                return 200, {"result": {}}
            case "DELETE", "/accounts/account/cfd_tunnel/tunnel-1" if not self.tunnels["tunnel-1"]["connected"]:
                return 200, {"result": self.tunnels.pop("tunnel-1")}
            case "GET", _ if address.endswith(".voicewell.test/"):
                return self._through_the_tunnel(address.removesuffix("/")), {}
            case "POST", "api.stripe.com/v1/checkout/sessions":
                return 200, {"url": "https://checkout.stripe.com/1"}
            case "GET", "api.stripe.com/v1/payment_intents/pi_1":
                # Stripe gives a charge's fee only when asked to write it out, and otherwise only its id.
                charge: Any = "ch_1"
                if request.url.params.get("expand[]") == "latest_charge.balance_transaction":
                    charge = {"balance_transaction": {"fee": 59}}
                return 200, {"id": "pi_1", "amount_received": 1000, "latest_charge": charge}
            case "GET", "api.stripe.com/v1/refunds" if request.url.params["payment_intent"] == "pi_1":
                return 200, {"data": self.refunds}
            case "POST", "api.stripe.com/v1/refunds":
                # As once it has forgotten the Idempotency-Key, which it may a day later, it refunds whatever is asked.
                self.refunds.insert(0, {"amount": int(sent["amount"]), "metadata": {"key": sent["metadata[key]"]}})
                if self.loses_the_next_refunds_answer:
                    self.loses_the_next_refunds_answer = False
                    raise httpx2.ReadTimeout("Stripe's answer was lost")
                return 200, {}
            case _:
                return 404, {"error": f"nothing is at {asked}"}

    def _through_the_tunnel(self, host: str) -> int:
        """The status Cloudflare answers with at `host`, an address of one of our sessions."""
        leads_to = [record["content"] for record in self.records.values() if record["name"] == host]
        rules = self.tunnels["tunnel-1"]["ingress"] if leads_to == ["tunnel-1.cfargotunnel.com"] else []
        if {"hostname": host, "service": "http://localhost:8080"} not in rules:
            return 530
        return 200 if self.session_serves else 502


CLOUDFLARE = "api.cloudflare.com/client/v4"
# What RunPod's list says each costs, as rented with the 50 GB of disk ours have.
COSTS = {"cost": 0.57, "disk": 50, "createdAt": "2026-01-01T00:00:00Z"}
CATALOG = [
    {"id": name, "manufacturer": "NVIDIA", "memory": memory, "secure": secure, "price": {"secure": price}}
    for name, memory, price, secure in (
        ("NVIDIA RTX A5000", 24, 0.57, True),
        ("NVIDIA RTX A4000", 16, 0.25, True),
        # RunPod has it on others' machines alone.
        ("NVIDIA RTX 3090", 24, 0.22, False),
        # Within $1 an hour, but not with its disk.
        ("NVIDIA L40", 48, 0.995, True),
    )
]
# RunPod says both in a 400: that no GPU of the Card is free, and that the ask itself is wrong.
NONE_FREE = (400, {"error": "There are no longer any instances available with the requested specifications."})
WRONG_ASK = (400, {"error": "stopAt must be in the future."})
RENTED = (201, {"id": "pod-1"})
FAILED = (500, {"error": "Internal error"})


def on_the_real_adapters(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Voicewell, Suppliers]:
    """The Front desk as it is deployed, but for its clock, its disk and the Home shelf, with `Suppliers` for the web."""
    suppliers = Suppliers()

    async def answer(_transport: httpx2.AsyncHTTPTransport, request: httpx2.Request) -> httpx2.Response:
        return await suppliers.answer(request)

    monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", answer)
    settings = {
        "RUNPOD_API_KEY": "runpod-key",
        "GOOGLE_CLIENT_ID": "voicewell-client",
        "OWNER_EMAIL": "owner@voicewell.test",
        "FRONT_DESK_ADDRESS": ADDRESS,
        "STRIPE_SECRET_KEY": "sk_live_1",
        "STRIPE_WEBHOOK_SECRET": "whsec_1",
        "CLOUDFLARE_API_TOKEN": "cloudflare-token",
        "TIGRIS_HOME_BUCKET": "bucket",
        "TIGRIS_HOME_KEY_ID": "key-id",
        "TIGRIS_HOME_SECRET": "secret",
        "ANTHROPIC_KEY_RUNPOD_SECRET": "anthropic",
        "HUGGINGFACE_TOKEN_RUNPOD_SECRET": "huggingface",
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    clock = SteppedClock.settling()
    outside = replace(real_outside(), clock=clock, shelf=FakeHomeShelf(clock), disk=tmp_path, phone_page=tmp_path)
    return Voicewell(outside, clock), suppliers


async def signed_in_with_credits(v: Voicewell) -> Page:
    """The page of someone who signed in, bought $10 of Credits on Stripe's page, and made a Group."""
    page = Page(v)
    assert isinstance(await page.ask(asks.SIGN_IN, asks.SignIn("another app's client")), asks.SignedOut)
    shown = await page.ask(asks.SIGN_IN, asks.SignIn("voicewell-client"))
    assert isinstance(shown, asks.AccountShown)
    page.sign_in = shown.sign_in
    page.group = await page.makes("Book club")
    assert await page.opens_checkout(1) == "https://checkout.stripe.com/1"
    checkout = {"payment_status": "paid", "payment_intent": "pi_1", "client_reference_id": "1"}
    body = json.dumps({"type": "checkout.session.completed", "data": {"object": checkout}}).encode()
    # Signed as Stripe says it signs (docs.stripe.com/webhooks#verify-manually), first with another's secret.
    for secret, credits in ((b"whsec_other", "$0.00"), (b"whsec_1", "$8.47")):
        signature = hmac.new(secret, b"1767225600." + body, hashlib.sha256).hexdigest()
        await v.told_by_stripe(body, {"Stripe-Signature": f"t=1767225600,v1={signature}"})
        assert (await page.account()).credits == credits
    return page


def test_a_whole_evening_is_said_to_each_supplier_in_its_own_words(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    v, suppliers = on_the_real_adapters(tmp_path, monkeypatch)
    suppliers.rents = {"NVIDIA RTX A4000": NONE_FREE, "NVIDIA RTX A5000": RENTED}

    async def evening() -> None:
        await v.opens()
        host = await signed_in_with_credits(v)
        ((_, checkout),) = suppliers.asked
        assert checkout["line_items[0][price_data][unit_amount]"] == "1000"
        assert checkout["line_items[0][price_data][currency]"] == "usd"
        assert (checkout["line_items[0][quantity]"], checkout["mode"]) == ("1", "payment")
        assert checkout["client_reference_id"] == "1"

        # The A4000 has none free, so the A5000 is rented, with its disk for $0.5774 an hour.
        hosts = await host.starts(FIRST)
        await v.until(1)
        rentals = [sent for asked, sent in suppliers.asked if asked == "POST api.runpod.io/v2/pods"]
        assert [sent["gpu"]["id"] for sent in rentals] == ["NVIDIA RTX A4000", "NVIDIA RTX A5000"]
        rental = rentals[1]
        name, settings = rental["name"], rental["env"]
        assert (rental["cloud"], rental["gpu"]["count"], rental["disk"]) == ("SECURE", 1, 50)
        assert datetime.fromisoformat(rental["stopAt"]) == at(120)
        # RunPod deletes it once its script ends, and never runs that again.
        assert rental["restarts"] == {"policy": "NEVER", "terminateOnExit": True}
        assert rental["cmd"][0].startswith("#!/usr/bin/env bash")
        # RunPod fills in our keys, which no ask holds.
        assert settings["ANTHROPIC_API_KEY"] == "{{ RUNPOD_SECRET_anthropic }}"
        assert settings["HF_TOKEN"] == "{{ RUNPOD_SECRET_huggingface }}"
        assert settings["TUNNEL_TOKEN"] == "the tunnel's token"

        # The session calls in, but can be reached only once its tunnel leads to it.
        order = read_settings(settings, SessionOrder)
        session = FrontDeskOverTheWeb(order, lambda: Line(v))
        await session.call_in(SessionNow(HaikuUse(HAIKU, 0, 0), None))
        await v.passes(seconds=3)
        assert isinstance(await host.follows(FIRST), OnItsWay)
        suppliers.session_serves = True
        await v.passes(seconds=3)
        assert await host.follows(FIRST) == Ready(hosts, f"https://{name}.voicewell.test")

        await v.until(14)
        await session.call_in(SessionNow(HaikuUse(HAIKU, 0, 0), timedelta(0)))
        await v.until(15)
        receipt = await host.receipt(FIRST)
        assert receipt is not None
        # 14 minutes cost 13.47 cents. At $0.58 an hour they would be 13.53, so 14.
        assert (receipt["hourly_price"], receipt["total"]) == ("$0.58", "$0.13")
        assert [gpu["id"] for gpu in suppliers.gpus] == ["other", "cpu"]
        assert (suppliers.tunnels, suppliers.records) == ({}, {})

        suppliers.loses_the_next_refunds_answer = True
        refunded = await host.refunds()
        assert isinstance(refunded, asks.AccountShown) and refunded.refunded == "$8.34"
        await v.passes(minutes=61)
        assert [refund["amount"] for refund in suppliers.refunds] == [834]
        assert "hasn't confirmed" not in v.owner_runs("accounts")
        await v.closes()

    asyncio.run(evening())


@pytest.mark.parametrize(
    ("answered", "tried"),
    [
        (NONE_FREE, ["NVIDIA RTX A4000", "NVIDIA RTX A5000"]),
        (WRONG_ASK, ["NVIDIA RTX A4000"]),
        # It rented one all the same, which then failed, and bills on until it is ended.
        (FAILED, ["NVIDIA RTX A4000"]),
    ],
    ids=["none free", "a wrong ask", "failed"],
)
def test_only_runpods_words_that_none_is_free_move_a_start_on_to_the_next_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answered: tuple[int, Any], tried: list[str]
) -> None:
    v, suppliers = on_the_real_adapters(tmp_path, monkeypatch)
    suppliers.rents = dict.fromkeys(("NVIDIA RTX A4000", "NVIDIA RTX A5000"), answered)

    async def evening() -> None:
        await v.opens()
        host = await signed_in_with_credits(v)
        await host.starts(FIRST)
        await v.until(0, 30)
        for gpu in suppliers.gpus:
            gpu["status"] = "ERROR"
        await v.until(6)
        assert isinstance(await host.follows(FIRST), StartFailed)
        await v.closes()

    asyncio.run(evening())
    rentals = [sent["gpu"]["id"] for asked, sent in suppliers.asked if asked == "POST api.runpod.io/v2/pods"]
    assert rentals == tried
    assert [gpu["id"] for gpu in suppliers.gpus] == ["other", "cpu"]


def test_a_sign_in_that_google_fails_leaves_nothing_in_the_log_to_sign_in_with(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    v, suppliers = on_the_real_adapters(tmp_path, monkeypatch)
    suppliers.google_fails = True
    # Named, as the log also shows the lines of code that failed.
    token = "the-persons-token"

    async def evening() -> str:
        await v.opens()
        # What fails an ask reaches here, as it does the server, which logs all of it.
        with pytest.raises(Exception) as failed:
            await Page(v).ask(asks.SIGN_IN, asks.SignIn(token))
        await v.closes()
        return "".join(traceback.format_exception(failed.value))

    logged = asyncio.run(evening())
    assert "503" in logged
    assert token not in logged


# All of it at once, at random. A full run takes minutes, so is started by hand:
# uv run python -m voicewell.front_desk.trials 1000


def test_no_gpu_and_no_cent_goes_astray_on_evenings_when_much_goes_wrong() -> None:
    evenings = [played(number) for number in range(1, 13)]

    assert [(number, fault) for number, _, faults, _ in evenings for fault in faults] == []
    # They did rent GPUs, and more than one failed on them.
    assert sum(rented for _, rented, _, _ in evenings) > 20
