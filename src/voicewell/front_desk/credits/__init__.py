"""Credits: the money each Account holds, buys, is given and gets back. What sessions cost it is in `tabs`."""

import asyncio
import logging
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_DOWN, ROUND_HALF_UP, Decimal

from voicewell.front_desk.credits.ledger import Ledger, dollars
from voicewell.front_desk.credits.stripe import Stripe
from voicewell.front_desk.credits.tabs import Receipt, Tabs
from voicewell.front_desk.database import AccountId, Database
from voicewell.shared.clock import Clock

__all__ = ["BuyOffer", "Credits", "Statement", "dollars"]

log = logging.getLogger(__name__)

# What Buy offers, in US cents.
_BUY_AMOUNTS = (500, 1000, 2000, 5000)
# Stripe's standard fee for a US card, which Buy's breakdown shows before paying (stripe.com/pricing).
_STANDARD_FEE_SHARE = Decimal("0.029")
_STANDARD_FEE_CENTS = 30
# Voicewell's Cut: its share of what is paid less Stripe's fee.
_CUT_SHARE = Decimal("0.10")
# How often Stripe is asked again to make each refund it hasn't said is made. Guessed.
_REFUND_AGAIN_EVERY = timedelta(hours=1)


@dataclass(frozen=True)
class BuyOffer:
    """What a buyer `pays`, such as $10, and the Credits that `gets` at Stripe's standard fee, such as $8.47."""

    pays: str
    gets: str


@dataclass(frozen=True)
class RefundWaiting:
    """A refund of `amount` that left the Account's Credits at `asked_at`, which Stripe hasn't yet said is made. It is asked
    again until it does. `payment` is Stripe's own id."""

    payment: str
    amount: str
    asked_at: datetime


@dataclass(frozen=True)
class Statement:
    """All there is to say of an Account's money, each amount in words such as $5.00. `refundable` is what a refund would
    pay back now, and `refunded` what was since Credits were last bought, each None for nothing. `receipts` are newest first,
    and `buy_terms` says what is taken from a payment. Only where `real_money` may anyone but the owner be offered to buy."""

    credits: str
    unspent_gifts: str
    refundable: str | None
    refunded: str | None
    refunds_waiting: tuple[RefundWaiting, ...]
    receipts: tuple[Receipt, ...]
    buy_offers: tuple[BuyOffer, ...]
    buy_terms: str
    real_money: bool


class Credits:
    """The money of every Account, kept in `database` with the `tabs` it pays, and bought through `stripe`. Bought Credits and
    Gifts are kept apart. Gifts are spent first, then the oldest purchase, and none expires."""

    def __init__(self, database: Database, clock: Clock, stripe: Stripe, tabs: Tabs) -> None:
        self._database = database
        self._clock = clock
        self._stripe = stripe
        self._tabs = tabs
        self._ledger = Ledger(database, clock)
        # Set once a refund is taken, which wakes the one task that asks Stripe.
        self._refund_taken = asyncio.Event()
        with database.changing() as tables:
            tables.execute("CREATE TABLE IF NOT EXISTS closed_accounts (account INTEGER PRIMARY KEY)")

    @asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        """Until the block ends, has Stripe make every refund taken, each once, however often it must be asked."""
        refunding = asyncio.create_task(self._refunding())
        try:
            yield
        finally:
            refunding.cancel()

    async def _refunding(self) -> None:
        while True:
            self._refund_taken.clear()
            for refund in self._ledger.refunds_taken():
                try:
                    await self._stripe.refund(refund.payment, refund.cents, refund.key)
                    self._ledger.refund_made(refund.key)
                except Exception:
                    log.exception("Stripe didn't say %s was made; it is asked again", refund.key)
            wakes = [
                asyncio.ensure_future(self._refund_taken.wait()),
                asyncio.ensure_future(self._clock.sleep(_REFUND_AGAIN_EVERY.total_seconds())),
            ]
            try:
                await asyncio.wait(wakes, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for wake in wakes:
                    wake.cancel()

    def statement(self, account: AccountId) -> Statement:
        """`account`'s money now, that of a closed one too."""
        held = self._ledger.held(account)
        refundable, refunded = self._ledger.refundable(account), self._ledger.refunded(account)
        return Statement(
            credits=dollars(held.cents),
            unspent_gifts=dollars(held.gift_cents),
            refundable=dollars(refundable) if refundable else None,
            refunded=dollars(refunded) if refunded else None,
            refunds_waiting=tuple(
                RefundWaiting(refund.payment, dollars(refund.cents), refund.taken_at)
                for refund in self._ledger.refunds_taken(account)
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
        """The address of the Stripe page where `account` pays for the offer at the place `offer` in `buy_offers`, or None when
        there is no such offer. Whether the Account may buy at all is the caller's to know."""
        if offer not in range(len(_BUY_AMOUNTS)):
            return None
        return await self._stripe.checkout(account, _BUY_AMOUNTS[offer])

    async def told_by_stripe(self, body: bytes, headers: Mapping[str, str]) -> None:
        """Adds the Credits bought once Stripe confirms a payment, however often it does. Paid to a closed Account, they are
        refunded. When it fails, Stripe must be told so, and it tells again."""
        payment = await self._stripe.paid(body, headers)
        if payment is None:
            return
        with self._database.changing():
            self._ledger.add_purchase(payment, _cut(payment.paid_cents, payment.fee_cents))
            if payment.account in self.closed():
                self._take_to_refund(payment.account)

    def refund(self, account: AccountId) -> bool:
        """Takes all `account`'s unspent bought Credits at once, which `running` then pays back to the cards they came from.
        False, with nothing taken, while a Tab of its is open."""
        with self._database.changing():
            if self._tabs.any_open(account):
                return False
            self._take_to_refund(account)
            return True

    def close(self, account: AccountId) -> bool:
        """Refunds `account` as `refund` does, and for good: whatever is paid to it later is refunded too. False, with nothing
        done, while a Tab of its is open."""
        with self._database.changing() as tables:
            if not self.refund(account):
                return False
            tables.execute("INSERT INTO closed_accounts VALUES (?) ON CONFLICT DO NOTHING", (account,))
            return True

    def closed(self) -> tuple[AccountId, ...]:
        """Every Account closed, by number, whose money the owner's books still hold."""
        return tuple(account for (account,) in self._database.read("SELECT account FROM closed_accounts"))

    def give_gift(self, account: AccountId, cents: int, note: str) -> None:
        """Gives `account` a Gift of `cents`, with the owner's `note`."""
        self._ledger.give(account, cents, note)

    def take_back_gift(self, account: AccountId, cents: int, note: str) -> int:
        """Takes back up to `cents` of `account`'s unspent Gifts, with the owner's `note`. Answers how many it took."""
        return self._ledger.take_back(account, cents, note)

    def _take_to_refund(self, account: AccountId) -> None:
        self._ledger.take_to_refund(account)
        # The task it wakes runs only once this block has ended, as nothing in a block waits.
        self._refund_taken.set()


def _buy_offers() -> tuple[BuyOffer, ...]:
    offers = []
    for paid in _BUY_AMOUNTS:
        fee = int((paid * _STANDARD_FEE_SHARE).quantize(Decimal(1), ROUND_HALF_UP)) + _STANDARD_FEE_CENTS
        offers.append(BuyOffer(f"${paid // 100}", dollars(paid - fee - _cut(paid, fee))))
    return tuple(offers)


def _cut(paid_cents: int, fee_cents: int) -> int:
    """Voicewell's Cut of a payment of `paid_cents` from which Stripe took `fee_cents`, a half cent in the buyer's
    favour."""
    return int((_CUT_SHARE * (paid_cents - fee_cents)).quantize(Decimal(1), ROUND_HALF_DOWN))
