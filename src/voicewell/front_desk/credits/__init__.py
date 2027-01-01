import asyncio
from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_DOWN, ROUND_HALF_UP, Decimal
from typing import Literal

from voicewell.front_desk.credits.cents import NOTHING, Cents
from voicewell.front_desk.credits.ledger import Ledger, RefundTaken
from voicewell.front_desk.credits.stripe import Stripe
from voicewell.front_desk.credits.tabs import CreditsLeft, Tabs
from voicewell.hosting.database import Database
from voicewell.hosting.groups import AccountId
from voicewell.hosting.page_asks import BuyOffer, Receipt
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import first_done, started, stopped, tried

__all__ = ["Cents", "Credits", "CreditsLeft", "Statement", "Tabs"]

_BUY_AMOUNTS = (Cents(500), Cents(1000), Cents(2000), Cents(5000))
_STANDARD_FEE_SHARE = Decimal("0.029")
_STANDARD_FEE = Cents(30)
_CUT_SHARE = Decimal("0.10")
_REFUND_AGAIN_EVERY = timedelta(hours=1)
_REFUND_REACHES_THE_CARD_IN = timedelta(days=10)


@dataclass(frozen=True)
class RefundWaiting:
    payment: str
    amount: str
    asked_at: datetime


@dataclass(frozen=True)
class Statement:
    credits: str
    unspent_gifts: str
    refundable: str | None
    refunded: str | None
    refund_days: int
    refunds_waiting: tuple[RefundWaiting, ...]
    receipts: tuple[Receipt, ...]
    buy_offers: tuple[BuyOffer, ...]
    buy_terms: str
    real_money: bool


@dataclass(frozen=True)
class TakenBack:
    taken: str
    left: Statement


class Credits:
    def __init__(self, database: Database, clock: Clock, stripe: Stripe, *, tabs: Tabs) -> None:
        self._database = database
        self._clock = clock
        self._stripe = stripe
        self._tabs = tabs
        self._ledger = Ledger(database, clock)
        self._refund_taken = asyncio.Event()
        with database.changing() as tables:
            tables.execute("CREATE TABLE IF NOT EXISTS closed_accounts (account INTEGER PRIMARY KEY)")

    @asynccontextmanager
    async def running(self) -> AsyncGenerator[None, None]:
        refunding = started(self._refunding())
        try:
            yield
        finally:
            await stopped([refunding])

    async def _refunding(self) -> None:
        while True:
            self._refund_taken.clear()
            await tried(
                self._refund_all_taken(), if_it_fails="The refunds to make couldn't be read; they are read again"
            )
            await first_done(self._refund_taken.wait(), self._clock.sleep(_REFUND_AGAIN_EVERY.total_seconds()))

    async def _refund_all_taken(self) -> None:
        for refund in self._ledger.refunds_taken():
            await tried(self._refund(refund), if_it_fails=f"Stripe didn't say {refund.key} was made; it is asked again")

    async def _refund(self, refund: RefundTaken) -> None:
        await self._stripe.refund(refund.payment, refund.amount, key=refund.key)
        self._ledger.refund_made(refund.key)

    def statement(self, account: AccountId) -> Statement:
        held = self._ledger.held(account)
        refundable = self._ledger.refundable(account)
        refunded = self._ledger.on_its_way_back(account, made_since=self._clock.now() - _REFUND_REACHES_THE_CARD_IN)
        return Statement(
            credits=str(held.credits),
            unspent_gifts=str(held.gifts),
            refundable=str(refundable) if refundable != NOTHING else None,
            refunded=str(refunded) if refunded != NOTHING else None,
            refund_days=_REFUND_REACHES_THE_CARD_IN.days,
            refunds_waiting=tuple(
                RefundWaiting(refund.payment, str(refund.amount), refund.taken_at)
                for refund in self._ledger.refunds_taken_from(account)
            ),
            receipts=self._tabs.receipts(account),
            buy_offers=_buy_offers(),
            buy_terms=f"After Stripe's fee and Voicewell's {_CUT_SHARE:.0%}",
            real_money=not self._stripe.test_mode,
        )

    async def buy(self, account: AccountId, offer: int) -> str | None:
        if offer not in range(len(_BUY_AMOUNTS)):
            return None
        return await self._stripe.checkout(account, _BUY_AMOUNTS[offer])

    async def told_by_stripe(self, body: bytes, headers: Mapping[str, str]) -> None:
        payment = await self._stripe.paid(body, headers)
        if payment is None:
            return
        with self._database.changing():
            self._ledger.add_purchase(payment, _cut(payment.paid, fee=payment.fee))
            if payment.account in self.closed():
                self._take_to_refund(payment.account)

    def refund(self, account: AccountId, amount: str) -> Literal["refunded", "still_hosting", "refundable_changed"]:
        with self._database.changing():
            if self._tabs.any_open(account):
                return "still_hosting"
            if self._ledger.refundable(account) != Cents.typed(amount):
                return "refundable_changed"
            self._take_to_refund(account)
            return "refunded"

    def close(self, account: AccountId) -> bool:
        with self._database.changing() as tables:
            if self._tabs.any_open(account):
                return False
            self._take_to_refund(account)
            tables.execute("INSERT INTO closed_accounts VALUES (?) ON CONFLICT DO NOTHING", account)
            return True

    def closed(self) -> tuple[AccountId, ...]:
        return tuple(self._database.read("SELECT account FROM closed_accounts", AccountId))

    def give_gift(self, account: AccountId, gift: Cents, note: str) -> Statement:
        self._ledger.give(account, gift, note)
        return self.statement(account)

    def take_back_gift(self, account: AccountId, most: Cents, note: str) -> TakenBack:
        taken = self._ledger.take_back(account, most, note)
        return TakenBack(str(taken), self.statement(account))

    def _take_to_refund(self, account: AccountId) -> None:
        self._ledger.take_to_refund(account)
        self._refund_taken.set()


def _buy_offers() -> tuple[BuyOffer, ...]:
    offers = []
    for paid in _BUY_AMOUNTS:
        fee = Cents.rounded(paid.count * _STANDARD_FEE_SHARE, ROUND_HALF_UP) + _STANDARD_FEE
        offers.append(BuyOffer(str(paid).removesuffix(".00"), str(paid - fee - _cut(paid, fee=fee))))
    return tuple(offers)


def _cut(paid: Cents, *, fee: Cents) -> Cents:
    return Cents.rounded(_CUT_SHARE * (paid - fee).count, ROUND_HALF_DOWN)
