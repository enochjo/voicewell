import asyncio
import itertools
import math
from base64 import b64encode
from collections.abc import Mapping
from dataclasses import dataclass

import httpx2

from voicewell.front_desk.accounts.google import GoogleAccount
from voicewell.front_desk.credits.stripe import PaymentId
from voicewell.front_desk.faked import Line, members_in, money_in
from voicewell.front_desk.main import STRIPE_PATH
from voicewell.front_desk.trials.asking import Asking, Host, cents_in, unless_lost
from voicewell.front_desk.trials.on_a_gpu import MadeUpSession, MadeUpSessions
from voicewell.front_desk.website import asks
from voicewell.hosting import page_asks
from voicewell.hosting.groups import GroupId
from voicewell.hosting.page_asks import Hosting, OnItsWay, Ready, SessionOver, StartFailed, Visiting
from voicewell.shared.desk_link import GuestKey, HostKey
from voicewell.shared.wire import read_others

_RECEIPT_WITHIN_SECONDS = 120
_READS_FOR_SECONDS = 20
_GUEST_LOOKS_AT_MOST = 30
_STRIPES_STANDARD_FEE_CENTS: Mapping[int, int] = {500: 45, 1000: 59, 2000: 88, 5000: 175}


@dataclass(frozen=True)
class _Called:
    payment: PaymentId


class Hosts:
    def __init__(self, sessions: MadeUpSessions, asking: Asking) -> None:
        self._sessions = sessions
        self._asking = asking
        self._voicewell = sessions.voicewell
        self._story = sessions.story
        self._clock = sessions.story.clock
        self._luck = sessions.luck
        self._random = sessions.luck.random
        self._invites: list[GuestKey] = []
        self._numbers = itertools.count(1)
        self._told_they_are_last: set[GroupId] = set()
        self.every = [
            Host(GoogleAccount(f"google-{one}", f"Host {one}", f"host-{one}@voicewell.test"))
            for one in range(self._random.randint(1, 4))
        ]

    def gift(self, host: Host, cents: int) -> None:
        self._voicewell.owner_runs("gift", host.person.email, f"{cents / 100:.2f}", "for", "the", "evening")
        host.gets(cents, at=self._clock.now())

    async def spends_the_evening(self, host: Host) -> None:
        while not host.sign_in:
            google_id_token = self._voicewell.google.signed(host.person)
            shown = await self._asking.insisted(asks.SIGN_IN, asks.SignIn(google_id_token))
            if isinstance(shown, page_asks.AccountShown):
                host.signs_in(shown.sign_in)
        self.gift(host, self._random.choice((10, 16, 30, 100, 2000)))
        for _ in range(self._random.randint(1, 4)):
            await self._clock.sleep(self._random.expovariate(1 / self._luck.waits))
            if self._luck.happens(chance=0.2):
                await self._buys(host)
            if self._luck.happens(chance=0.15):
                await self._asking.insisted(asks.REFUND, asks.Refund(host.sign_in))
            if self._invites and self._luck.happens(chance=0.4):
                await self._visits(host, self._random.choice(self._invites))
            if self._luck.happens(chance=0.3) and (groups := (await self._asking.account(host)).groups):
                await self._removes_someone(host, self._random.choice(groups).id)
            await self._starts(host)

    async def _removes_someone(self, host: Host, group: GroupId) -> None:
        members = [each for each in members_in(await self._asking.account(host)) if each.group == group]
        if not members:
            return
        going = self._random.choice(members)
        does = "leaves" if going.you else f"removes {going.name} from"
        self._story.tell(f"{host.person.name} {does} Group {group}")
        last = members == [going]
        if last:
            self._told_they_are_last.add(group)
        await self._clock.sleep(self._random.expovariate(1 / _READS_FOR_SECONDS))
        remove = asks.RemoveMember(host.sign_in, group, going.account, group_may_go=last)
        shown = await self._asking.insisted(asks.REMOVE_MEMBER, remove)
        left = (
            [each for each in members_in(shown) if each.group == group]
            if isinstance(shown, page_asks.AccountShown)
            else []
        )
        if going in left and (last or left != [going]):
            self._story.fault("someone removed from a Group is still its Member")
        is_kept = f"Group {group}, " in self._voicewell.owner_runs("voices")
        if not is_kept and group not in self._told_they_are_last:
            self._story.fault(f"Group {group} went, and nobody was told they were its last Member")

    async def _starts(self, host: Host) -> None:
        while not (groups := (await self._asking.account(host)).groups):
            await self._asking.asked(
                page_asks.MAKE_GROUP,
                page_asks.MakeGroup(host.sign_in, f"Group {next(self._numbers)} of {host.person.name}"),
            )
        group = self._random.choice(groups)
        key = HostKey(b64encode(self._random.randbytes(page_asks.KEY_BYTES)).decode())
        self._story.tell(f"{host.person.name} starts a session for {group.name}")
        cancel_overtakes = self._luck.happens(chance=0.05)
        if cancel_overtakes:
            await self._asking.insisted(page_asks.END_OR_CANCEL, page_asks.EndOrCancel(key))
        session = self._sessions.by_key[key] = MadeUpSession(host, group.name)
        started = await self._asking.insisted(
            page_asks.START_SESSION, page_asks.StartSession(host.sign_in, group.id, key, None)
        )
        if not isinstance(started, Hosting):
            del self._sessions.by_key[key]
            if isinstance(started, Visiting):
                await self._visits(host, started.guest_key)
            return
        session.is_hosted()
        if not started.costs_credits or "Anthropic" not in started.sound_goes:
            self._story.fault(f"{host.person.name} isn't told what a session costs, or where its sound goes")
        self._invites.append(started.guest_key)
        if cancel_overtakes:
            await self._ends(key)
            return
        if await self._gets_ready(key):
            await self._holds(key)

    async def _gets_ready(self, key: HostKey) -> bool:
        gives_up_after = self._random.uniform(0, 300) if self._luck.happens(chance=0.25) else math.inf
        while isinstance(
            on := await self._asking.insisted(page_asks.FOLLOW_START, page_asks.FollowStart(key)), OnItsWay
        ):
            if on.expected_seconds <= 0:
                self._story.fault(f"a start is expected to take {on.expected_seconds} s")
            if on.elapsed_seconds >= gives_up_after:
                await self._ends(key)
                return False
            await self._clock.sleep(5)
        if not isinstance(on, Ready):
            self._story.tell(f"{self._sessions.by_key[key].host.person.name} is told {on}")
        return isinstance(on, Ready)

    async def _holds(self, key: HostKey) -> None:
        await self._clock.sleep(self._random.expovariate(1 / 900))
        way = self._random.choice(("in the session", "at the Front desk", "both ways", "never"))
        self._story.tell(f"{self._sessions.by_key[key].host.person.name} ends it {way}")
        if way in ("in the session", "both ways"):
            self._sessions.is_ended_in_itself(key)
        if way in ("at the Front desk", "both ways"):
            await self._ends(key)
            await self._is_given_a_receipt(key)

    async def _ends(self, key: HostKey) -> None:
        session = self._sessions.by_key[key]
        session.is_asked_to_end(self._clock.now())
        await self._asking.insisted(page_asks.END_OR_CANCEL, page_asks.EndOrCancel(key))
        session.is_said_to_end(self._clock.now())
        self._story.tell(f"{session.host.person.name}'s billing has stopped")
        on = await self._asking.insisted(page_asks.FOLLOW_START, page_asks.FollowStart(key))
        if isinstance(on, OnItsWay | Ready):
            self._story.fault("a session went on after its Host ended it")
        elif isinstance(on, SessionOver) and on.was_live and session.live_at is None:
            self._story.fault("a session that never was live is said to have been")

    async def _is_given_a_receipt(self, key: HostKey) -> None:
        since = self._clock.now()
        while isinstance(await self._asking.insisted(asks.SEE_RECEIPT, asks.SeeReceipt(key)), asks.NoReceiptYet):
            if (self._clock.now() - since).total_seconds() > _RECEIPT_WITHIN_SECONDS:
                if not self._luck.out_between(since, until=self._clock.now()):
                    self._story.fault("a Host had no Receipt 2 minutes after ending a session")
                return
            await self._clock.sleep(5)

    async def _visits(self, host: Host, guest_key: GuestKey) -> None:
        follow = page_asks.FollowStart(guest_key)
        looks = 1
        while (
            isinstance(on := await self._asking.insisted(page_asks.FOLLOW_START, follow), OnItsWay)
            and looks < _GUEST_LOOKS_AT_MOST
        ):
            looks += 1
            await self._clock.sleep(10)
        joined = await self._asking.insisted(asks.BECOME_A_MEMBER, asks.BecomeAMember(host.sign_in, guest_key))
        if isinstance(on, SessionOver | StartFailed) and isinstance(joined, asks.BecameAMember):
            self._story.fault("a Guest told a session was over became a Member of its Group")
        if isinstance(joined, asks.BecameAMember) and self._luck.happens(chance=0.5):
            signed_in = [each for each in self.every if each.sign_in]
            await asyncio.gather(*(self._removes_someone(each, joined.group.id) for each in signed_in))
        await self._asking.insisted(page_asks.END_OR_CANCEL, page_asks.EndOrCancel(HostKey(guest_key)))

    async def _buys(self, host: Host) -> None:
        offers = money_in(await self._asking.account(host)).buy_offers
        number = self._random.randrange(len(offers))
        opened = await self._asking.insisted(asks.BUY, asks.Buy(host.sign_in, number))
        assert isinstance(opened, asks.CheckoutOpened)
        await self._clock.sleep(self._random.uniform(5, 100))
        cents = self._voicewell.stripe.checkouts[opened.address][1]
        fee = self._random.choice((_STRIPES_STANDARD_FEE_CENTS[cents], 100))
        given = ((cents - fee) * 9 + 5) // 10
        offered = cents_in(offers[number].pays), cents_in(offers[number].gets)
        if offered[0] != cents or (fee == _STRIPES_STANDARD_FEE_CENTS[cents] and offered[1] != given):
            self._story.fault(f"a Host pays {cents} cents and gets {given}, but was offered {offers[number]}")
        called = self._voicewell.stripe.pay(opened.address, fee)
        told = 0
        while told < self._random.randint(1, 2):
            answer = await unless_lost(
                Line(self._voicewell).asks("POST", path=STRIPE_PATH, body=called.body, headers=called.headers)
            )
            told += answer is not None and answer.status_code == httpx2.codes.OK
            await self._clock.sleep(5)
        host.gets(given, at=self._clock.now())
        host.pays(read_others(called.body, _Called).payment)
