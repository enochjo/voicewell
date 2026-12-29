import asyncio
from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from voicewell.front_desk.credits.costs import Bill, BillSoFar, NothingToPay, SessionCost
from voicewell.front_desk.credits.ledger import Ledger
from voicewell.front_desk.credits.refund_life import RefundKey
from voicewell.front_desk.credits.stripe import Stripe
from voicewell.front_desk.credits.tabs import Receipt, Tabs
from voicewell.front_desk.database import AccountId, Database
from voicewell.shared.clock import Clock
from voicewell.shared.money import Money, dollars, whole_cents, whole_cents_half_down, whole_dollars
from voicewell.shared.tasks import first_done, started, stopped, tried

__all__ = [
    "Bill",
    "BillSoFar",
    "BuyOffer",
    "Credits",
    "NothingToPay",
    "Receipt",
    "SessionCost",
    "Statement",
    "Tabs",
]

_BUY_AMOUNTS = (500, 1000, 2000, 5000)
_STANDARD_FEE_SHARE = Decimal("0.029")
_STANDARD_FEE_CENTS = 30
_CUT_SHARE = Decimal("0.10")
_REFUND_AGAIN_EVERY = timedelta(hours=1)


@dataclass(frozen=True)
class BuyOffer:
    pays: Money
    gets: Money


@dataclass(frozen=True)
class RefundWaiting:
    payment: str
    amount: Money
    asked_at: datetime


@dataclass(frozen=True)
class Statement:
    credits: Money
    unspent_gifts: Money
    refundable: Money | None
    refunded: Money | None
    refunds_waiting: tuple[RefundWaiting, ...]
    receipts: tuple[Receipt, ...]
    buy_offers: tuple[BuyOffer, ...]
    buy_terms: str
    real_money: bool


@dataclass(frozen=True)
class TakenBack:
    taken: Money
    left: Statement


@dataclass(frozen=True)
class _ClosedAccount:
    account: AccountId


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
            await self._try_every_refund()
            await first_done(self._refund_taken.wait(), self._clock.sleep(_REFUND_AGAIN_EVERY.total_seconds()))

    async def _try_every_refund(self) -> None:
        await tried(self._refund_all_taken(), if_it_fails="The refunds to make couldn't be read; they are read again")

    async def _refund_all_taken(self) -> None:
        for key in self._ledger.refunds_to_make():
            await tried(self._refund(key), if_it_fails=f"Stripe didn't say {key} was made; it is asked again")

    async def _refund(self, key: RefundKey) -> None:
        taken = self._ledger.refund_taken(key)
        if taken is not None:
            await self._stripe.refund(taken)
            self._ledger.refund_made(key)

    def statement(self, account: AccountId) -> Statement:
        held = self._ledger.held(account)
        refundable, refunded = self._ledger.refundable(account), self._ledger.refunded(account)
        return Statement(
            credits=dollars(held.cents),
            unspent_gifts=dollars(held.gift_cents),
            refundable=dollars(refundable) if refundable else None,
            refunded=dollars(refunded) if refunded else None,
            refunds_waiting=tuple(
                RefundWaiting(refund.payment, amount=dollars(refund.cents), asked_at=refund.taken_at)
                for refund in self._ledger.refunds_taken_from(account)
            ),
            receipts=self._tabs.receipts(account),
            buy_offers=_buy_offers(),
            buy_terms=(
                f"Stripe takes {_STANDARD_FEE_SHARE:.1%} and {dollars(_STANDARD_FEE_CENTS)}, then Voicewell takes "
                f"{_CUT_SHARE:.0%} of the rest."
            ),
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
            self._ledger.add_purchase(payment, _cut(payment.paid_cents, fee_cents=payment.fee_cents))
            if payment.account in self.closed():
                self._take_to_refund(payment.account)

    def refund(self, account: AccountId) -> bool:
        with self._database.changing():
            if self._tabs.any_open(account):
                return False
            self._take_to_refund(account)
            return True

    def close(self, account: AccountId) -> bool:
        with self._database.changing() as tables:
            if not self.refund(account):
                return False
            tables.execute("INSERT INTO closed_accounts VALUES (?) ON CONFLICT DO NOTHING", (account,))
            return True

    def closed(self) -> tuple[AccountId, ...]:
        rows = self._database.read(_ClosedAccount, "SELECT account FROM closed_accounts")
        return tuple(row.account for row in rows)

    def give_gift(self, account: AccountId, cents: int, note: str) -> Statement:
        self._ledger.give(account, cents, note)
        return self.statement(account)

    def take_back_gift(self, account: AccountId, cents: int, note: str) -> TakenBack:
        taken = self._ledger.take_back(account, cents, note)
        return TakenBack(dollars(taken), self.statement(account))

    def _take_to_refund(self, account: AccountId) -> None:
        self._ledger.take_to_refund(account)
        self._refund_taken.set()


def _buy_offers() -> tuple[BuyOffer, ...]:
    offers = []
    for paid in _BUY_AMOUNTS:
        fee = whole_cents(paid * _STANDARD_FEE_SHARE) + _STANDARD_FEE_CENTS
        offers.append(BuyOffer(whole_dollars(paid), gets=dollars(paid - fee - _cut(paid, fee_cents=fee))))
    return tuple(offers)


def _cut(paid_cents: int, *, fee_cents: int) -> int:
    return whole_cents_half_down(_CUT_SHARE * (paid_cents - fee_cents))
