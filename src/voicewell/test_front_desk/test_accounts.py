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
import pytest

from voicewell.front_desk.accounts.google import GoogleAccount
from voicewell.front_desk.faked import FakedVoicewell, Line
from voicewell.front_desk.groups import Group, GroupId
from voicewell.front_desk.main import STRIPE_PATH
from voicewell.front_desk.sessions import OnItsWay, Ready, SessionOver, StartFailed, YourSession
from voicewell.front_desk.website import asks
from voicewell.front_desk.website.asks import Ask, Record
from voicewell.gpus import Card
from voicewell.gpus.runpod.fake import FakeGpu
from voicewell.shared.clock.stepped import SettlingLoop, SteppedClock
from voicewell.shared.desk_link import (
    CODE_PATH,
    EnrolledVoice,
    GuestKey,
    HaikuUse,
    HostKey,
    Orders,
    SessionOrder,
    VoiceForgotten,
    VoiceId,
    keep_calling_in,
    secret_header,
)
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.settings import read_settings
from voicewell.shared.wire import read_exactly, written

A5000 = Card("NVIDIA RTX A5000", Decimal("0.60"), 24, "NVIDIA")
HAIKU = "claude-haiku-5-5"
ANN, BOB = EnrolledVoice(VoiceId("ann"), "Ann", (0.5, 0.25)), EnrolledVoice(VoiceId("bob"), "Bob", (0.25, 0.5))
BOOTS_IN = 10
NEVER = 1e6


class Voicewell(FakedVoicewell):
    def __init__(self, disk: Path) -> None:
        self.clock = SteppedClock.settling()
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

    async def told_by_stripe(self, body: bytes, headers: Mapping[str, str]) -> int:
        return (await Line(self).asks("POST", path=STRIPE_PATH, body=body, headers=headers)).status_code

    async def fetches_the_code(self, secret: str) -> httpx2.Response:
        return await Line(self).asks("GET", path=CODE_PATH, body=b"", headers=secret_header(secret))

    async def signed_in(self, name: str) -> "Page":
        page = Page(self)
        shown = await page.ask(asks.SIGN_IN, asks.SignIn(self.google.signed(google_account(name))))
        assert isinstance(shown, asks.AccountShown)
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
        self.sign_in = ""
        self.group = Group(GroupId(0), "")

    async def ask[Asked: Record, Answer: Record](self, ask: Ask[Asked, Answer], asked: Asked) -> Answer:
        answer = await self._answered(ask.path, asked)
        assert answer.status_code == 200, f"{asked} was refused"
        read = read_exactly(answer.text, ask.answers)
        assert read is not None, f"{asked} was answered {answer.text}"
        return read

    async def is_refused[Asked: Record, Answer: Record](self, ask: Ask[Asked, Answer], asked: Asked) -> bool:
        return (await self._answered(ask.path, asked)).status_code == 400

    async def _answered(self, path: str, asked: Record) -> httpx2.Response:
        return await Line(self._voicewell).asks("POST", path=path, body=written(asked), headers={})

    async def account(self) -> asks.AccountShown:
        shown = await self.ask(asks.SEE_ACCOUNT, asks.SeeAccount(self.sign_in))
        assert isinstance(shown, asks.AccountShown)
        return shown

    async def makes(self, group: str) -> Group:
        made = await self.ask(asks.MAKE_GROUP, asks.MakeGroup(self.sign_in, group))
        assert isinstance(made, asks.GroupMade)
        return made.group

    async def says_whose_voice(self, group: Group, voice: EnrolledVoice, *, mine: bool) -> None:
        await self.ask(asks.SAY_WHOSE_VOICE, asks.SayWhoseVoice(self.sign_in, group.id, voice.id, mine))

    async def deletes_voice(self, group: Group, voice: EnrolledVoice) -> None:
        await self.ask(asks.DELETE_VOICE, asks.DeleteVoice(self.sign_in, group.id, voice.id))

    async def voices(self) -> list[tuple[int, str, str]]:
        return [(voice.group, voice.name, voice.whose) for voice in (await self.account()).voices]

    async def starts(self, key: HostKey) -> YourSession:
        started = await self.ask(asks.START_SESSION, asks.StartSession(self.sign_in, self.group.id, key))
        assert isinstance(started, YourSession)
        return started

    async def follows(self, key: str) -> OnItsWay | Ready | StartFailed | SessionOver:
        return await self.ask(asks.FOLLOW_START, asks.FollowStart(key))

    async def ends(self, key: HostKey) -> None:
        await self.ask(asks.END_OR_CANCEL, asks.EndOrCancel(key))

    async def receipt(self, key: HostKey) -> dict[str, object] | None:
        answer = await self.ask(asks.SEE_RECEIPT, asks.SeeReceipt(key))
        return None if isinstance(answer, asks.NoReceiptYet) else asdict(answer)

    async def joins(self, guest_key: GuestKey) -> asks.BecameAMember | asks.MembershipRefused | asks.SignedOut:
        return await self.ask(asks.BECOME_A_MEMBER, asks.BecomeAMember(self.sign_in, guest_key))

    async def removes(self, member: asks.Member, *, group_may_go: bool = False) -> asks.AccountShown:
        remove = asks.RemoveMember(self.sign_in, member.group, member.account, group_may_go)
        shown = await self.ask(asks.REMOVE_MEMBER, remove)
        assert isinstance(shown, asks.AccountShown)
        return shown

    async def opens_checkout(self, offer: int) -> str:
        opened = await self.ask(asks.BUY, asks.Buy(self.sign_in, offer))
        assert isinstance(opened, asks.CheckoutOpened)
        return opened.address

    async def refunds(self) -> asks.AccountShown | asks.EndSessionFirst | asks.SignedOut:
        return await self.ask(asks.REFUND, asks.Refund(self.sign_in))

    async def deletes_the_account(self) -> asks.EndSessionFirst | asks.SignedOut:
        return await self.ask(asks.DELETE_ACCOUNT, asks.DeleteAccount(self.sign_in))


class OnItsGpu:
    def __init__(self, voicewell: Voicewell, gpu: FakeGpu, settings: Mapping[str, str]) -> None:
        self._voicewell = voicewell
        self.gpu = gpu
        self.order = read_settings(settings, SessionOrder)
        self.line = Line(voicewell)
        self.front_desk = FrontDeskOverTheWeb(self.order, lambda: self.line)
        self.serves = False
        self.haiku = HaikuUse(HAIKU, 0, 0)
        self.orders: Orders | None = None
        self.told_to_end_at: datetime | None = None
        self._ended: asyncio.Future[datetime] = asyncio.get_running_loop().create_future()
        self.last_voice: EnrolledVoice | None = None
        self.hangs = False

    async def runs(self, ready_in: float) -> None:
        await self._voicewell.clock.sleep(BOOTS_IN)
        if (await self._voicewell.fetches_the_code(self.order.session_secret)).status_code != 200:
            await self._voicewell.clock.sleep(int(self.gpu.settings["STAYS_SECONDS_AFTER_FAILING"]))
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


@pytest.fixture
def voicewell(tmp_path: Path) -> Voicewell:
    return Voicewell(tmp_path)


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


def saved_on(disk: Path) -> bytes:
    return b"".join(file.read_bytes() for file in disk.iterdir())


def voices_kept(v: Voicewell) -> dict[int, list[str]]:
    listed = v.owner_runs("voices").splitlines()
    return {int(re.findall(r"\d+", line)[0]): re.findall(r"\b(?:Ann|Bob)\b", line) for line in listed}


def amounts(said: str) -> list[str]:
    return re.findall(r"-?\$\d+\.\d\d", said)


v = voicewell


@on_an_evening
async def test_each_phone_signs_in_with_google_and_stays_so_until_that_phone_signs_out(v: Voicewell) -> None:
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
    assert made.name == "독서 모임"
    assert (await tablet.account()).groups == (made,)
    assert v.runpod.gpus == []


@on_an_evening
async def test_a_phone_is_signed_out_after_90_days_unused_and_never_while_in_use(v: Voicewell) -> None:
    phone, tablet = await v.signed_in("Enoch"), await v.signed_in("Enoch")

    for _use in range(2):
        await v.closes()
        await v.passes(minutes=60 * 24 * 60)
        await v.opens()
        await phone.account()

    assert await tablet.ask(asks.SEE_ACCOUNT, asks.SeeAccount(tablet.sign_in)) == asks.SignedOut("voicewell-client")
    await phone.account()


@on_an_evening
async def test_a_phone_in_use_all_day_has_the_database_copied_only_once(v: Voicewell) -> None:
    phone = await v.signed_in("Enoch")
    await v.passes(minutes=2)
    copied = v.shelf.kept_at("")

    for _hour in range(23):
        await v.passes(minutes=60)
        await phone.account()
    assert v.shelf.kept_at("") == copied

    await v.passes(minutes=60)
    await phone.account()
    await v.passes(minutes=2)
    assert v.shelf.kept_at("") != copied


@on_an_evening
async def test_a_sign_in_lasts_past_a_restart_but_cant_be_read_from_what_is_saved(v: Voicewell, tmp_path: Path) -> None:
    phone = await v.signed_in("Enoch")
    await v.passes(minutes=2)
    await v.closes()

    saved = saved_on(tmp_path) + b"".join(v.shelf.files.values())
    assert saved.count(b"enoch@voicewell.test") >= 2
    assert phone.sign_in.encode() not in saved

    await v.opens()
    await phone.account()


@on_an_evening
async def test_a_group_shows_to_its_members_alone_and_only_they_start_its_sessions(v: Voicewell) -> None:
    host, stranger = await v.host("Enoch"), await v.host("Sam")

    assert (await host.account()).groups == (host.group,)
    assert (await stranger.account()).groups == (stranger.group,)
    for group in (host.group.id, GroupId(99)):
        start = asks.StartSession(stranger.sign_in, group, FIRST)
        assert await stranger.ask(asks.START_SESSION, start) == asks.NotAMember()
    await v.passes(minutes=5)
    assert v.runpod.gpus == []


@on_an_evening
async def test_an_invite_lets_a_guest_in_and_into_the_group_and_gives_no_power_over_the_session(v: Voicewell) -> None:
    host = await v.host()
    key = (await host.starts(FIRST)).guest_key
    guest, late = await v.signed_in("Sam"), await v.signed_in("Ann")
    await v.until(1)
    assert isinstance(await guest.joins(key), asks.MembershipRefused)
    await v.until(2)

    await guest.ends(HostKey(key))
    assert await guest.receipt(HostKey(key)) is None
    assert isinstance(await guest.joins(GuestKey("made-up")), asks.MembershipRefused)
    assert isinstance(await guest.joins(GuestKey(FIRST)), asks.MembershipRefused)
    assert (await guest.account()).groups == ()
    assert await guest.joins(key) == await guest.joins(key) == asks.BecameAMember(host.group)
    assert (await guest.account()).groups == (await host.account()).groups == (host.group,)
    assert await guest.follows("made-up") == SessionOver(was_live=False)

    await v.until(10)
    assert isinstance(await guest.follows(key), Ready)
    await host.ends(FIRST)
    for minutes in (10, 11, 40):
        await v.until(minutes)
        assert await late.follows(key) == await host.follows(FIRST) == SessionOver(was_live=True)
        assert isinstance(await late.joins(key), asks.MembershipRefused)
    assert (await late.account()).groups == ()
    assert await late.receipt(HostKey(key)) is None


@on_an_evening
async def test_members_see_one_anothers_names_and_any_of_them_may_leave_or_remove_another(v: Voicewell) -> None:
    host, guest, stranger = await v.host("Enoch"), await v.signed_in("Sam"), await v.host("Ann")
    key = (await host.starts(FIRST)).guest_key
    await v.until(2)
    await guest.joins(key)
    enoch, sam = (await host.account()).members

    assert [(member.name, member.you) for member in (enoch, sam)] == [("Enoch", True), ("Sam", False)]
    assert [member.you for member in (await guest.account()).members] == [False, True]
    for page in (host, guest, stranger):
        shown = await page.account()
        assert "@" not in written(shown)
        assert {member.group for member in shown.members} == {group.id for group in shown.groups}

    assert await stranger.removes(sam) == await stranger.account()
    assert (await host.account()).members == (enoch, sam)

    for _ in range(2):
        assert (await host.removes(sam)).members == (enoch,)
        assert (await guest.account()).groups == ()
    start = asks.StartSession(guest.sign_in, host.group.id, SECOND)
    assert await guest.ask(asks.START_SESSION, start) == asks.NotAMember()
    assert (await guest.removes(enoch)).groups == ()
    assert (await host.account()).members == (enoch,)

    assert await guest.joins(key) == asks.BecameAMember(host.group)
    assert (await guest.removes(enoch)).groups == (host.group,)
    assert (await host.account()).groups == ()
    for _ in range(2):
        assert (await guest.removes(sam, group_may_go=True)).groups == ()


@on_an_evening
async def test_a_group_its_last_member_leaves_goes_with_its_voices_and_the_session_they_host_goes_on(
    v: Voicewell,
) -> None:
    host = await v.host()
    family = await host.makes("Family")
    key = (await host.starts(FIRST)).guest_key
    await v.until(2)
    await v.sessions[0].front_desk.keep_voice(BOB)
    assert voices_kept(v) == {1: ["Bob"], 2: []}
    (alone, _) = (await host.account()).members

    assert alone in (await host.removes(alone)).members
    assert voices_kept(v) == {1: ["Bob"], 2: []}

    assert (await host.removes(alone, group_may_go=True)).groups == (family,)

    assert voices_kept(v) == {2: []}
    assert await v.sessions[0].front_desk.keep_voice(ANN) == VoiceForgotten()
    assert isinstance(await (await v.signed_in("Sam")).joins(key), asks.MembershipRefused)
    await v.until(10)
    assert isinstance(await host.follows(FIRST), Ready)
    await host.ends(FIRST)
    await v.until(11)
    receipt = await host.receipt(FIRST)
    assert receipt is not None
    assert (receipt["group"], receipt["ended_at"]) == ("Book club", at(10))
    assert [each.total for each in (await host.account()).receipts] == [receipt["total"]]
    assert v.runpod.still_rented == []
