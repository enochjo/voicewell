"""The random trials of the Front desk: made-up Hosts, sessions and an owner use it for an evening, over the web and by
scripts/desk alone, while asks are lost, suppliers fail and it restarts. Whatever happens, no GPU and no cent goes astray.
`uv run python -m voicewell.front_desk.trials 1000` plays evenings; `--evening 7` plays number 7 again, and tells it."""

import argparse
import asyncio
import contextlib
import json
import logging
import math
import re
import sys
import tempfile
from base64 import b64encode
from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from random import Random
from typing import TYPE_CHECKING

import httpx2
from starlette.types import ASGIApp

from voicewell.front_desk.accounts.google import GoogleAccount
from voicewell.front_desk.accounts.google.fake import FakeGoogleSignIn
from voicewell.front_desk.command import desk_command
from voicewell.front_desk.credits.stripe.fake import FakeStripe
from voicewell.front_desk.credits.tabs import Receipt
from voicewell.front_desk.main import STRIPE_PATH, Outside, assembled
from voicewell.front_desk.sessions import (
    GivenToSessions,
    OnItsWay,
    Ready,
    SessionOver,
    StartFailed,
    YourSession,
)
from voicewell.front_desk.sessions.cloudflare.fake import FakeCloudflare
from voicewell.front_desk.website import asks
from voicewell.front_desk.website.asks import Ask
from voicewell.gpus import Card, GpuState, RentedGpu, RunPodFailed
from voicewell.gpus.runpod.fake import FakeGpu, FakeRunPod, Trouble
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.desk_link import EnrolledVoice, HaikuUse, Orders, SessionOrder, keep_calling_in
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.home_shelf.fake import FakeHomeShelf
from voicewell.shared.settings import read_settings
from voicewell.shared.wire import read_any_version, written

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

ADDRESS = "https://desk.test"
CARDS = (
    Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA"),
    Card("NVIDIA RTX A5000", Decimal("0.5774404761904761904761904762"), 24, "NVIDIA"),
    Card("NVIDIA L4", Decimal("0.98"), 24, "NVIDIA"),
)
MINUTE = timedelta(minutes=1)
# The longest RunPod leaves out a GPU that runs, less than the 2 minutes it is given.
LEFT_OUT_AT_MOST = 100
# Within this of a session's end its GPU is gone, while nothing fails: a minute to hear so, half a minute to leave, and the
# rest for RunPod to list it and to answer.
GONE_WITHIN = timedelta(minutes=5)


@dataclass
class Host:
    """A made-up person, with the mark they are signed in with, and what they were given and paid for in cents of Credits."""

    person: GoogleAccount
    sign_in: str = ""
    given: int = 0
    payments: list[str] = field(default_factory=list)
    # When money last came in.
    money_came_at: datetime = datetime.min.replace(tzinfo=UTC)


@dataclass
class MadeUpSession:
    """What truly became of one session, as those in it know it, whatever the Front desk says."""

    host: Host
    group: str
    # When the Front desk first took the tap that started it in, and whether its page heard that it hosts it.
    started_at: datetime | None = None
    hosted: bool = False
    # When the page first asked to end it, and when it was answered so.
    end_asked_at: datetime | None = None
    end_answered_at: datetime | None = None
    # When its address first answered, so Phones could be in it.
    live_at: datetime | None = None
    # When it ended, by itself or as told, whether the Front desk answered its last call, and when it was told.
    ended_at: datetime | None = None
    end_heard: bool = False
    told_at: datetime | None = None
    # When its program failed, and when it was cut off while it ran.
    failed_at: datetime | None = None
    cut_off_at: datetime | None = None
    # Whether it ever ran on with no way to reach the Front desk.
    was_alone: bool = False
    haiku: HaikuUse = HaikuUse("claude-haiku-5-5", 0, 0)


class Evening:
    """One evening at the Front desk, on a clock of its own, its every chance following from its `number`. `faults` says what
    went wrong that never may, and `story` what happened."""

    def __init__(self, number: int, disk: Path) -> None:
        self.faults: list[str] = []
        self.story: list[str] = []
        self._random = Random(number)
        self._clock = SteppedClock.settling()
        # How often this evening an ask is lost on its way, or its answer is, and how often a session fails by itself.
        self._lost = self._random.choice((0, 0.02, 0.1, 0.25))
        self._fails = self._random.choice((0, 0.1, 0.4))
        # How often RunPod takes many seconds to answer, and how many seconds the Front desk usually stays up, and a Host
        # waits between two sessions.
        self._slow = self._random.choice((0.05, 0.6))
        self._stays_up = self._random.choice((300, 3600))
        self._waits = self._random.choice((20, 600))
        # Whether RunPod rents all evening without a word of it, and may list a GPU only long after.
        self._rents_unsaid = self._random.random() < 0.05
        # Whether suppliers fail and the Front desk restarts, until the evening's end, when everything settles.
        self._restless = self._random.random() < 0.85
        self._calm = not self._restless
        # Every stretch in which something the sessions need was out of reach.
        self._out: list[tuple[datetime, datetime]] = []
        self._runpod_back_at = self._clock.now()
        self._hosts = [
            Host(GoogleAccount(f"google-{one}", f"Host {one}", f"host-{one}@voicewell.test"))
            for one in range(self._random.randint(1, 4))
        ]
        # Every session a Host started, by its Host key, and the ones running, with what ends each.
        self._sessions: dict[str, MadeUpSession] = {}
        self._running: dict[str, asyncio.Future[datetime]] = {}
        # Which one serves behind each tunnel.
        self._serving: dict[str, str] = {}
        self._invites: list[str] = []
        # The Front desk, while it is up.
        self._desk: ASGIApp | None = None
        self._google = FakeGoogleSignIn("client")
        self._stripe = FakeStripe(test_mode=False)
        self._runpod = FakeRunPod(self._clock, CARDS, program=self._session)
        self._runpod.has_free = lambda _card: self._calm or self._random.random() < 0.8
        self._runpod.trouble = self._runpods_trouble
        self._runpod.takes = lambda _ask: self._takes(self._slow)
        self._runpod.shows = self._shown
        # Each GPU's spells of being left out of RunPod's list, or shown as stopped, though it runs.
        self._spells: dict[str, list[tuple[datetime, datetime, bool]]] = {}
        self._cloudflare = FakeCloudflare(self._clock)
        self._cloudflare.fails = lambda: not self._calm and self._random.random() < 0.04
        self._cloudflare.takes = lambda: self._takes(slow=0.05)
        self._cloudflare.serves = self._reached
        self._outside = Outside(
            clock=self._clock,
            runpod=self._runpod,
            cloudflare=self._cloudflare,
            google=self._google,
            stripe=self._stripe,
            shelf=FakeHomeShelf(self._clock),
            disk=disk,
            phone_page=disk,
            owner_email="owner@voicewell.test",
            given_to_sessions=GivenToSessions(ADDRESS, "anthropic-key", "hf-token"),
        )

    async def play(self) -> int:
        """Plays the evening to its end, and says how many GPUs it rented."""
        await self._clock.run_until(self._evening())
        return len(self._runpod.gpus)

    async def _evening(self) -> None:
        desk = asyncio.create_task(self._front_desk())
        others = [asyncio.create_task(other()) for other in (self._suppliers, self._owner)] if self._restless else []
        await asyncio.gather(*(self._host(host) for host in self._hosts))
        self._tell("everyone goes home, and nothing fails any more")
        self._calm = True
        self._stripe.unreachable = self._stripe.loses_answers = False
        # Long enough for the longest session to end itself, and for the hourly sweep after it.
        await self._clock.sleep(timedelta(hours=4).total_seconds())
        await self._check()
        for task in (desk, *others):
            task.cancel()
        await asyncio.gather(desk, *others, return_exceptions=True)

    # What goes wrong outside.

    async def _front_desk(self) -> None:
        """Serves the Front desk, stopping it at any moment and starting it again on the same disk."""
        while True:
            desk = assembled(self._outside)
            self._desk = desk.web_app()
            async with desk.running():
                await self._clock.sleep(self._random.expovariate(1 / self._stays_up))
                if self._calm:
                    await asyncio.Event().wait()
                self._desk = None
            down = self._random.uniform(1, 40) if self._random.random() < 0.7 else self._random.uniform(40, 400)
            self._out.append((self._clock.now(), self._clock.now() + timedelta(seconds=down)))
            self._tell(f"the Front desk stops for {down:.0f} s")
            await self._clock.sleep(down)
            self._tell("the Front desk is up again")

    async def _suppliers(self) -> None:
        """Puts RunPod, and Stripe, out of reach now and then."""
        while True:
            await self._clock.sleep(self._random.expovariate(1 / 2400))
            if self._calm:
                return
            self._stripe.unreachable, self._stripe.loses_answers = self._random.choice(((True, False), (False, True)))
            away = self._random.uniform(5, 360)
            self._runpod_back_at = self._clock.now() + timedelta(seconds=away)
            self._out.append((self._clock.now(), self._runpod_back_at))
            self._tell(f"RunPod and Stripe are out of reach for {away:.0f} s")
            await self._clock.sleep(away)
            self._stripe.unreachable = self._stripe.loses_answers = False

    def _runpods_trouble(self, ask: str) -> Trouble | None:
        if self._calm:
            return None
        away = self._clock.now() < self._runpod_back_at
        if ask == "rent" and self._rents_unsaid:
            self._out.append((self._clock.now(), self._clock.now() + MINUTE / 2))
            return Trouble.ANSWER_LOST
        if not away and self._random.random() >= (0.12 if ask == "rent" else 0.03):
            return None
        trouble = self._random.choice((Trouble.NOT_REACHED, Trouble.ANSWER_LOST, *([] if away else [Trouble.REFUSED])))
        self._out.append((self._clock.now(), self._clock.now() + MINUTE / 2))
        self._tell(f"RunPod: {ask} meets {trouble.name}")
        return trouble

    def _takes(self, slow: float) -> float:
        if self._calm or self._random.random() < 0.5:
            return 0
        return self._random.uniform(3, 30) if self._random.random() < slow else self._random.uniform(0.1, 3)

    def _shown(self, gpu: RentedGpu) -> RentedGpu | None:
        """`gpu` as RunPod lists it: now and then left out, or as stopped, for a while, though it runs."""
        if gpu.gpu not in self._spells:
            starts = [gpu.rented_at + timedelta(seconds=wait) for wait in range(0, 7200, 900)]
            self._spells[gpu.gpu] = [
                (
                    start,
                    start + timedelta(seconds=self._random.uniform(5, LEFT_OUT_AT_MOST)),
                    self._random.random() < 0.6,
                )
                for start in starts
                if self._random.random() < 0.3 and self._restless
            ]
            if self._rents_unsaid and not self._calm:
                listed_at = gpu.rented_at + timedelta(seconds=self._random.uniform(0, 900))
                self._spells[gpu.gpu].append((gpu.rented_at, listed_at, True))
        for start, end, left_out in self._spells[gpu.gpu]:
            if start <= self._clock.now() < end:
                return None if left_out else RentedGpu(**{**vars(gpu), "state": GpuState.STOPPED})
        return gpu

    def _reached(self, name: str) -> bool:
        """Whether the session of the tunnel `name` serves, which first makes it live."""
        if (key := self._serving.get(name)) is None:
            return False
        if self._sessions[key].live_at is None:
            self._sessions[key].live_at = self._clock.now()
            self._tell(f"{name} is live")
        return True

    async def carried(self, request: httpx2.Request) -> httpx2.Response:
        """The Front desk's answer to `request`, unless either is lost on its way."""
        asked_lost, answer_lost = (not self._calm and self._random.random() < self._lost for _ in range(2))
        if self._desk is None or asked_lost:
            await self._clock.sleep(self._random.choice((0.1, 10)))
            raise httpx2.ConnectError("the made-up line lost the ask")
        asked_at = self._clock.now()
        try:
            answer = await httpx2.ASGITransport(self._desk).handle_async_request(request)
            await answer.aread()
        except Exception as failed:  # noqa: BLE001 - whatever it is, the Front desk failed an ask, which is told
            self._fault(f"the Front desk failed {request.url.path}: {failed!r}")
            return httpx2.Response(500)
        if request.url.path == asks.START_SESSION.path:
            started = self._sessions[json.loads(request.content)["host_key"]]
            started.started_at = started.started_at or asked_at
        if self._clock.now() != asked_at:
            self._fault(f"{request.url.path} kept its asker waiting on the network")
        if answer_lost:
            raise httpx2.ReadTimeout("the made-up line lost the answer")
        return answer

    # A session, on its rented GPU.

    async def _session(self, settings: Mapping[str, str]) -> None:
        """What runs on the GPU given `settings`: the start script, then the session, which may fail at any moment."""
        order = read_settings(settings, SessionOrder)
        session = self._sessions[order.host_key]
        name = next(gpu.name for gpu in self._runpod.gpus if gpu.settings["SESSION_SECRET"] == order.session_secret)
        try:
            await self._clock.sleep(self._random.uniform(10, 60))
            if not await self._code_fetched(settings):
                session.failed_at = self._clock.now()
                self._tell(f"{name} gets no code")
                await self._clock.sleep(90)
                return
            await self._clock.sleep(self._random.uniform(60, 200) if self._random.random() < 0.95 else 700)
            if self._random.random() < self._fails:
                session.failed_at = self._clock.now()
                self._tell(f"{name} fails to start")
                await self._clock.sleep(90)
                return
            self._serving[name] = order.host_key
            await self._serves(name, order, session)
        except asyncio.CancelledError:
            if session.ended_at is None and session.failed_at is None:
                session.cut_off_at = self._clock.now()
            self._tell(f"the GPU of {name} is ended")
            raise
        finally:
            self._serving.pop(name, None)
            self._running.pop(order.host_key, None)

    async def _code_fetched(self, settings: Mapping[str, str]) -> bool:
        name, value = settings["CODE_HEADER"].split(": ")
        for wait in (1, 2, 4, 8, 16, 32):
            with contextlib.suppress(httpx2.TransportError):
                async with httpx2.AsyncClient(transport=Line(self)) as client:
                    if (await client.get(settings["CODE_ADDRESS"], headers={name: value})).status_code == 200:
                        return True
            await self._clock.sleep(wait)
        return False

    async def _serves(self, name: str, order: SessionOrder, session: MadeUpSession) -> None:
        """The session itself, from when it can let Phones in until it has ended and saved its voices, or failed."""
        ended = self._running[order.host_key] = asyncio.get_running_loop().create_future()
        alone = False

        def told(orders: Orders) -> None:
            if orders.end and not ended.done():
                session.told_at = self._clock.now()
                self._tell(f"{name} is told to end")
                ended.set_result(self._clock.now())

        front_desk = FrontDeskOverTheWeb(order, lambda: Line(self, cut=alone))
        calling = asyncio.create_task(keep_calling_in(front_desk, self._clock, lambda: session.haiku, ended, told))
        try:
            ends_itself_at = self._clock.now() + timedelta(minutes=self._random.expovariate(1 / 60))
            fails_at = self._clock.now() + timedelta(minutes=self._random.uniform(0, 30))
            fails, spends = self._random.random() < self._fails, self._random.choice((100, 2_000, 100_000))
            while not ended.done():
                await self._clock.sleep(5)
                if ended.done():
                    break
                # Until someone is in it, there is nothing to translate.
                if session.live_at is not None:
                    more = self._random.randint(0, spends), self._random.randint(0, spends) // 5
                    session.haiku = session.haiku.and_more(*more)
                if self._clock.now() >= min(ends_itself_at, order.end_by):
                    self._tell(f"{name} ends by itself")
                    ended.set_result(self._clock.now())
                if fails and self._clock.now() >= fails_at:
                    if self._random.random() < 0.5:
                        session.failed_at = self._clock.now()
                        self._tell(f"{name} fails")
                        return
                    # The road to the Front desk is gone, or back, and the session runs on.
                    session.was_alone, alone = True, not alone
                    fails_at += timedelta(minutes=self._random.uniform(1, 30))
                    self._tell(f"{name} is {'cut off from' if alone else 'back with'} the Front desk")
            session.ended_at = ended.result()
            heard, _ = await asyncio.wait(
                (calling, asyncio.ensure_future(self._clock.sleep(240))), return_when="FIRST_COMPLETED"
            )
            session.end_heard = calling in heard
            self._tell(f"{name} has ended, and the Front desk {'knows' if session.end_heard else 'never heard'}")
            await front_desk.keep_voice(EnrolledVoice(name, "Ann", (0.5, 0.25)))
            await self._clock.sleep(self._random.uniform(0, 10))
        finally:
            calling.cancel()

    # What its Hosts and its owner do.

    async def _host(self, host: Host) -> None:
        """One Host's evening: some money, and a few sessions, sometimes one after another in several Groups."""
        while not host.sign_in:
            shown = await self._insisted(asks.SIGN_IN, asks.SignIn(self._google.signed(host.person)))
            host.sign_in = shown.sign_in if isinstance(shown, asks.AccountShown) else ""
        while not (await self._account(host)).groups:
            await self._asked(asks.MAKE_GROUP, asks.MakeGroup(host.sign_in, f"Group of {host.person.name}"))
        self._gift(host, self._random.choice((10, 16, 30, 100, 2000)))
        for _ in range(self._random.randint(1, 4)):
            await self._clock.sleep(self._random.expovariate(1 / self._waits))
            if self._random.random() < 0.2:
                await self._buys(host)
            if self._random.random() < 0.15:
                await self._insisted(asks.REFUND, asks.Refund(host.sign_in))
            if self._invites and self._random.random() < 0.4:
                await self._visits(host, self._random.choice(self._invites))
            await self._starts(host)

    async def _starts(self, host: Host) -> None:
        """Taps Start, waits or cancels, and once in, stays a while and ends the session, one way or another, or leaves it on."""
        group = self._random.choice((await self._account(host)).groups)
        key = b64encode(self._random.randbytes(asks.KEY_BYTES)).decode()
        self._tell(f"{host.person.name} starts a session for {group.name}")
        cancel_overtakes = self._random.random() < 0.05
        if cancel_overtakes:
            await self._insisted(asks.END_OR_CANCEL, asks.EndOrCancel(key))
        session = self._sessions[key] = MadeUpSession(host, group.name)
        started = await self._insisted(asks.START_SESSION, asks.StartSession(host.sign_in, group.id, key))
        if not isinstance(started, YourSession) or not started.hosting:
            del self._sessions[key]
            if isinstance(started, YourSession):
                await self._visits(host, started.guest_key)
            return
        session.hosted = True
        self._invites.append(started.guest_key)
        if cancel_overtakes:
            await self._ends(key)
            return
        gives_up_after = self._random.uniform(0, 300) if self._random.random() < 0.25 else math.inf
        while isinstance(on := await self._insisted(asks.FOLLOW_START, asks.FollowStart(key)), OnItsWay):
            if on.elapsed_seconds >= gives_up_after:
                await self._ends(key)
                return
            await self._clock.sleep(5)
        if not isinstance(on, Ready):
            self._tell(f"{host.person.name} is told {on}")
            return
        await self._clock.sleep(self._random.expovariate(1 / 900))
        way = self._random.choice(("in the session", "at the Front desk", "both ways", "never"))
        self._tell(f"{host.person.name} ends it {way}")
        ended = self._running.get(key)
        if way in ("in the session", "both ways") and ended is not None and not ended.done():
            session.end_asked_at = session.end_asked_at or self._clock.now()
            ended.set_result(self._clock.now())
        if way in ("at the Front desk", "both ways"):
            await self._ends(key)
            await self._is_given_a_receipt(key)

    async def _ends(self, key: str) -> None:
        session = self._sessions[key]
        session.end_asked_at = session.end_asked_at or self._clock.now()
        await self._insisted(asks.END_OR_CANCEL, asks.EndOrCancel(key))
        session.end_answered_at = session.end_answered_at or self._clock.now()
        self._tell(f"{session.host.person.name}'s billing has stopped")
        if isinstance(await self._insisted(asks.FOLLOW_START, asks.FollowStart(key)), OnItsWay | Ready):
            self._fault("a session went on after its Host ended it")

    async def _is_given_a_receipt(self, key: str) -> None:
        since = self._clock.now()
        while isinstance(await self._insisted(asks.SEE_RECEIPT, asks.SeeReceipt(key)), asks.NoReceiptYet):
            if self._clock.now() > since + 2 * MINUTE:
                if not self._out_between(since, self._clock.now()):
                    self._fault("a Host had no Receipt 2 minutes after ending a session")
                return
            await self._clock.sleep(5)

    async def _visits(self, host: Host, guest_key: str) -> None:
        """Opens an Invite link, waits to get in, and becomes a Member. Its key ends nothing."""
        for _ in range(30):
            on = await self._insisted(asks.FOLLOW_START, asks.FollowStart(guest_key))
            if not isinstance(on, OnItsWay):
                break
            await self._clock.sleep(10)
        await self._insisted(asks.BECOME_A_MEMBER, asks.BecomeAMember(host.sign_in, guest_key))
        await self._insisted(asks.END_OR_CANCEL, asks.EndOrCancel(guest_key))

    async def _buys(self, host: Host) -> None:
        opened = await self._insisted(asks.BUY, asks.Buy(host.sign_in, self._random.randint(0, 3)))
        assert isinstance(opened, asks.CheckoutOpened)
        await self._clock.sleep(self._random.uniform(5, 100))
        cents = self._stripe.checkouts[opened.address][1]
        body, headers = self._stripe.pay(opened.address, fee_cents=100)
        told = 0
        # Stripe tells of a payment until it is answered, and sometimes once more.
        while told < self._random.randint(1, 2):
            with contextlib.suppress(httpx2.TransportError):
                async with httpx2.AsyncClient(base_url=ADDRESS, transport=Line(self)) as client:
                    told += (await client.post(STRIPE_PATH, content=body, headers=headers)).status_code == 200
            await self._clock.sleep(5)
        # What is left after the fee and the Cut of a tenth.
        host.given += (cents - 100) * 9 // 10
        host.payments.append(json.loads(body)["payment"])
        host.money_came_at = self._clock.now()

    async def _owner(self) -> None:
        """Runs scripts/desk now and then, beside the Front desk, up or not."""
        while True:
            await self._clock.sleep(self._random.expovariate(1 / 900))
            if self._calm:
                return
            match self._random.choice(("gift", "cap", "end", "look")):
                case "gift":
                    if (host := self._random.choice(self._hosts)).sign_in:
                        self._gift(host, self._random.choice((5, 50, 500)))
                case "cap":
                    self._scripts_desk("cap", str(self._random.randint(1, 5)))
                case "end":
                    self._owner_ends_one()
                case "look":
                    for words in (["accounts"], ["voices"], ["log"]):
                        with contextlib.suppress(SystemExit):
                            self._scripts_desk(*words)

    def _owner_ends_one(self) -> None:
        listed = re.findall(r"Session (\d+): (.*), hosted by (\S+), started", self._scripts_desk("sessions"))
        if not listed:
            return
        number, group, email = self._random.choice(listed)
        started = [one for one in self._sessions.values() if (one.group, one.host.person.email) == (group, email)]
        # Which one it is isn't known while a page still waits to hear whether it started another.
        if all(one.hosted for one in started):
            self._scripts_desk("end", number)
            started[-1].end_asked_at = started[-1].end_asked_at or self._clock.now()
            started[-1].end_answered_at = started[-1].end_answered_at or self._clock.now()
            self._tell(f"the owner ends session {number}, of {group}")

    def _gift(self, host: Host, cents: int) -> None:
        self._scripts_desk("gift", host.person.email, f"{cents / 100:.2f}", "for", "the", "evening")
        host.given += cents
        host.money_came_at = self._clock.now()

    def _scripts_desk(self, *words: str) -> str:
        return desk_command(words, assembled(self._outside))

    async def _account(self, host: Host) -> asks.AccountShown:
        shown = await self._insisted(asks.SEE_ACCOUNT, asks.SeeAccount(host.sign_in))
        assert isinstance(shown, asks.AccountShown), "a Host stays signed in all evening"
        return shown

    async def _insisted[Asked: DataclassInstance, Answer](self, ask: Ask[Asked, Answer], asked: Asked) -> Answer:
        """What a page is answered that makes `ask` until it is."""
        while (answer := await self._asked(ask, asked)) is None:
            await self._clock.sleep(2)
        return answer

    async def _asked[Asked: DataclassInstance, Answer](self, ask: Ask[Asked, Answer], asked: Asked) -> Answer | None:
        """What a page is answered that makes `ask` once, or None when that gets lost."""
        try:
            async with httpx2.AsyncClient(base_url=ADDRESS, transport=Line(self)) as client:
                answer = await client.post(ask.path, content=written(asked))
        except httpx2.TransportError:
            return None
        if answer.status_code != 200:
            self._fault(f"{asked} was answered {answer.status_code}")
        return read_any_version(answer.text, ask.answers)

    # What never may be, whatever happened.

    async def _check(self) -> None:
        for gpu in self._runpod.still_rented:
            self._fault(f"the GPU {gpu.name} is rented for ever")
        for name in self._cloudflare.tunnels:
            self._fault(f"the tunnel {name} is left for ever")
        paid: dict[str, int] = {host.sign_in: 0 for host in self._hosts}
        for key, session in self._sessions.items():
            gpus = [gpu for gpu in self._runpod.gpus if gpu.settings["HOST_KEY"] == key]
            on = await self._insisted(asks.FOLLOW_START, asks.FollowStart(key))
            if not isinstance(on, SessionOver | StartFailed):
                self._fault(f"a session of {session.group} is never over")
            answer = await self._insisted(asks.SEE_RECEIPT, asks.SeeReceipt(key))
            receipt = answer if isinstance(answer, Receipt) else None
            if receipt is not None:
                paid[session.host.sign_in] += _cents(receipt.total)
            if len(gpus) > 1:
                self._fault(f"a session of {session.group} has {len(gpus)} GPUs")
            elif gpus:
                self._check_session(session, gpus[0], receipt)
            elif receipt is not None:
                self._fault(f"a session of {session.group} with no GPU has a Receipt")
        for host in self._hosts:
            await self._check_money(host, paid[host.sign_in])

    def _check_session(self, session: MadeUpSession, gpu: FakeGpu, receipt: Receipt | None) -> None:
        tapped, stopped_at = session.end_asked_at, session.told_at or session.cut_off_at
        assert session.started_at is not None
        renting_failed = self._out_between(session.started_at, gpu.rented_at + 5 * MINUTE)
        out_of_credits = receipt is not None and receipt.out_of_credits
        # No healthy session is ended.
        if stopped_at is not None and (tapped is None or stopped_at < tapped) and not out_of_credits:
            if session.live_at is not None:
                self._fault(f"{gpu.name} was live and well, and was ended")
            # The 10 minutes a start may take count from the ask, up to half a minute before RunPod rented it.
            elif stopped_at < gpu.rented_at + 9.5 * MINUTE and not renting_failed:
                self._fault(f"{gpu.name} was starting well, and was ended")
        # Its GPU goes soon after it ends.
        ends = [end for end in (session.end_answered_at, session.ended_at, session.failed_at) if end is not None]
        if ends and gpu.ended_at is not None:
            # Whatever was out of reach meanwhile is given its while again, and a minute to be asked once more.
            out = [min(end, gpu.ended_at) - start + MINUTE for start, end in self._out_between(min(ends), gpu.ended_at)]
            # One listed only once its session was given up is left to the hourly sweep.
            gone_within = GONE_WITHIN + (timedelta(hours=1) if self._rents_unsaid else timedelta(0))
            if gpu.ended_at > min(ends) + gone_within + sum(out, timedelta(0)):
                self._fault(f"{gpu.name} ended {gpu.ended_at - min(ends)} after its session")
        if receipt is None:
            if session.live_at is not None or not (renting_failed or tapped is not None):
                self._fault(f"{gpu.name} has no Receipt")
            return
        # Its Host pays for no more than there was, as far as RunPod's list a minute ago said, nor after their tap.
        assert gpu.ended_at is not None
        ends = [gpu.ended_at + 1.5 * MINUTE]
        ends += [session.end_answered_at] if session.end_answered_at is not None else []
        # A start is over at the tap, without waiting to hear whether it had just ended by itself.
        waited_for = session.end_heard and (session.live_at is not None or tapped is None)
        ends += [session.ended_at] if session.ended_at is not None and waited_for else []
        if receipt.ended_at > min(ends):
            self._fault(f"{gpu.name} is billed until {receipt.ended_at}, but ended at {min(ends)}")
        if not timedelta(0) <= gpu.rented_at - receipt.started_at + timedelta(milliseconds=1) <= MINUTE:
            self._fault(f"{gpu.name} is billed from {receipt.started_at}, but was rented at {gpu.rented_at}")
        said_all = session.end_heard and tapped is None and session.told_at is None and not session.was_alone
        used, billed = session.haiku, (receipt.input_tokens, receipt.output_tokens)
        if billed != (used.input_tokens, used.output_tokens) and (said_all or billed[0] > used.input_tokens):
            self._fault(f"{gpu.name} is billed {billed} tokens, and used {used}")
        if out_of_credits and _cents(receipt.credits_after) > 5 and session.host.money_came_at < receipt.ended_at:
            self._fault(f"{gpu.name} ended for want of Credits, with {receipt.credits_after} left")
        self._check_sums(gpu, receipt)

    def _check_sums(self, gpu: FakeGpu, receipt: Receipt) -> None:
        """Each Receipt adds up: from its own times and tokens, and the Card's price, follow all its figures."""

        def gpu_cents(minutes: int) -> int:
            return _whole(gpu.card.dollars_per_hour * 100 * minutes / 60)

        lasted = (receipt.ended_at - receipt.started_at) / MINUTE
        minutes = receipt.start_up_minutes + receipt.session_minutes
        haiku = _whole((receipt.input_tokens * Decimal("0.1") + receipt.output_tokens * Decimal("0.5")) / 10_000)
        # Its times are kept to the millisecond.
        if minutes not in (max(1, math.ceil(lasted)), math.ceil(lasted + 0.0001)):
            self._fault(f"{gpu.name} lasted {lasted} minutes and is billed {minutes}")
        parts = [_cents(cost) for cost in (receipt.start_up_cost, receipt.session_cost, receipt.translation_cost)]
        if parts != [gpu_cents(receipt.start_up_minutes), gpu_cents(minutes) - parts[0], haiku]:
            self._fault(f"{gpu.name}'s Receipt has a wrong cost: {receipt}")
        if sum(parts) != _cents(receipt.total):
            self._fault(f"{gpu.name}'s Receipt doesn't add up: {receipt}")

    async def _check_money(self, host: Host, paid: int) -> None:
        """Nothing is paid twice, and nothing owed is forgotten: Credits, Receipts and refunds make up all that came in."""
        shown = await self._insisted(asks.REFUND, asks.Refund(host.sign_in))
        if not isinstance(shown, asks.AccountShown):
            self._fault(f"{host.person.name} still can't be refunded")
            return
        await self._clock.sleep(60)
        refunded = sum(sum(self._stripe.refunds.get(payment, ())) for payment in host.payments)
        if _cents(shown.credits) != host.given - paid - refunded:
            self._fault(
                f"{host.person.name} got {host.given}, paid {paid} and was refunded {refunded} cents, but holds {shown.credits}"
            )
        if not isinstance(await self._insisted(asks.DELETE_ACCOUNT, asks.DeleteAccount(host.sign_in)), asks.SignedOut):
            self._fault(f"{host.person.name}'s Account can't be deleted")

    def _out_between(self, since: datetime, until: datetime) -> list[tuple[datetime, datetime]]:
        """Every stretch between when the Front desk was down, or RunPod or an ask of it failed."""
        return [(start, end) for start, end in self._out if start <= until and end > since]

    def _tell(self, what: str) -> None:
        self.story.append(f"{self._clock.now():%H:%M:%S} {what}")

    def _fault(self, what: str) -> None:
        self.faults.append(what)
        self._tell(f"FAULT: {what}")


class Line(httpx2.AsyncBaseTransport):
    """A line to the Front desk of `evening`, on which asks and answers get lost, all of them while `cut`."""

    def __init__(self, evening: Evening, *, cut: bool = False) -> None:
        self._evening = evening
        self._cut = cut

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        if self._cut:
            raise httpx2.ConnectError("the made-up line is cut")
        return await self._evening.carried(request)


def _cents(worded: str) -> int:
    """An amount of money as Voicewell words it, such as -$0.03, in cents."""
    return int(Decimal(worded.replace("$", "")) * 100)


def _whole(cents: Decimal) -> int:
    return int(cents.quantize(Decimal(1), ROUND_HALF_UP))


class _Unexpected(logging.Handler):
    """Hears the Front desk log what went wrong, and makes a fault of all but the failures an evening makes up."""

    def __init__(self, evening: Evening) -> None:
        super().__init__(logging.ERROR)
        self._evening = evening

    def emit(self, record: logging.LogRecord) -> None:
        failed = record.exc_info[1] if record.exc_info else None
        if not isinstance(failed, RunPodFailed | ConnectionError | httpx2.TransportError):
            self._evening.faults.append(f"the Front desk logged: {record.getMessage()}: {failed!r}")


def played(number: int) -> tuple[int, int, list[str], list[str]]:
    """Plays evening `number`: that number, how many GPUs it rented, its faults and its story."""
    with tempfile.TemporaryDirectory() as disk:
        evening = Evening(number, Path(disk))
        log = logging.getLogger("voicewell")
        log.propagate = False
        log.addHandler(hears := _Unexpected(evening))
        try:
            rented = asyncio.run(evening.play())
        finally:
            log.removeHandler(hears)
    return number, rented, evening.faults, evening.story


def main() -> None:
    """Plays as many evenings as asked, new ones each time unless told which, and exits 1 if any had a fault."""
    parser = argparse.ArgumentParser(prog="python -m voicewell.front_desk.trials", description="The random trials.")
    parser.add_argument("evenings", type=int, nargs="?", default=100, help="how many evenings to play")
    parser.add_argument("--first", type=int, default=Random().randrange(1_000_000), help="the first one's number")
    parser.add_argument("--evening", type=int, help="play the one evening of this number, and tell all that happened")
    parser.add_argument("--at-once", type=int, default=2, help="how many to play at once")
    words = parser.parse_args()
    if words.evening is not None:
        _, rented, faults, story = played(words.evening)
        print("\n".join(story))
        print(f"Evening {words.evening} rented {rented} GPUs and had {len(faults)} faults.")
        sys.exit(1 if faults else 0)
    print(f"Playing evenings {words.first} to {words.first + words.evenings - 1}.")
    gpus = faulty = 0
    with ProcessPoolExecutor(words.at_once) as players:
        for number, rented, faults, _ in players.map(played, range(words.first, words.first + words.evenings)):
            gpus += rented
            faulty += bool(faults)
            for fault in faults:
                print(f"Evening {number}: {fault}", flush=True)
    print(f"{words.evenings} evenings, {gpus} GPUs rented, {faulty} evenings with a fault.")
    sys.exit(1 if faulty else 0)


if __name__ == "__main__":
    main()
