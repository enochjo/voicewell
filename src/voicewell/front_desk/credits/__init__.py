"""Credits: each Account's money, kept as a record of lines in whole cents that are only ever added to, never changed.
An Account's Credits are what its lines add up to, and never expire. Gift Credits are kept apart from bought ones."""

import asyncio
import logging
import math
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_DOWN, ROUND_HALF_UP, Decimal
from typing import Literal

from voicewell.front_desk.credits.receipts import MINUTE, HostedSession, KeptBill, Receipts, billed, gpu_cents
from voicewell.front_desk.credits.stripe import Stripe
from voicewell.front_desk.credits.wording import dollars, worded_day
from voicewell.front_desk.database import FrontDeskDatabase
from voicewell.shared.anthropic import TokensUsed
from voicewell.shared.clock import Clock
from voicewell.shared.phone_link import BuyOffer, Receipt

__all__ = ["DELETED", "Credits", "HostedSession", "worded_day"]

log = logging.getLogger(__name__)

# Whose money record the lines of every deleted Account are kept as, so the owner's accounts and Stripe's still add up.
# No Google id looks like it.
DELETED = "deleted"

# How many minutes of a GPU an Account's Credits must cover to start a session on it.
FIRST_MINUTES = 10
# What Haiku's translations in a session's first 10 minutes may cost, in US cents, on top of its GPU's. Guessed.
HAIKU_ALLOWANCE_CENTS = 10

# What Buy offers, in US cents.
BUY_AMOUNTS = (500, 1000, 2000, 5000)
# Each amount Buy offers, by its place among the offers, as a Phone names it.
_OFFERED = {str(place): cents for place, cents in enumerate(BUY_AMOUNTS)}
# Stripe's standard fee for a US card, which Buy's breakdown shows before paying (stripe.com/pricing).
STANDARD_FEE_SHARE = Decimal("0.029")
STANDARD_FEE_CENTS = 30
# Voicewell's Cut: its share of what is paid less Stripe's fee.
CUT_SHARE = Decimal("0.10")
# How often Stripe is asked again to make each refund it hasn't said is made. An unmeasured starting value.
REFUND_AGAIN_EVERY = timedelta(hours=1)

# Every kind of line in the money record: a session's are its start-up minutes, its minutes once ready, and Haiku's.
type LineKind = Literal["gift", "gift_taken_back", "bought", "start_up", "session", "haiku", "refunded"]


@dataclass(frozen=True)
class Statement:
    """An Account's money, as its Phone shows it: its Credits, what a refund would pay back now and what was refunded
    since Credits were last bought, each None when nothing, and the Receipts of its ended sessions, newest first."""

    credits: str
    refundable: str | None
    refunded: str | None
    receipts: tuple[Receipt, ...]


class Credits:
    """The money record of every Account, by its Google id, kept in `database` beside the `receipts` of what it was
    charged. `clock` times each line, and Credits are bought through `stripe`."""

    def __init__(self, database: FrontDeskDatabase, clock: Clock, stripe: Stripe) -> None:
        self._database = database
        self._clock = clock
        self._stripe = stripe
        self.receipts = Receipts(database)
        with database.changing() as tables:
            # Each payment Stripe confirmed, by its Stripe id, so each adds Credits once.
            tables.execute(
                "CREATE TABLE IF NOT EXISTS payments (id TEXT PRIMARY KEY, account TEXT NOT NULL, "
                "paid_cents INTEGER NOT NULL, fee_cents INTEGER NOT NULL, cut_cents INTEGER NOT NULL)"
            )
            # Each line's Gift part is decided as it is added, so Gifts stay apart from bought Credits ever after.
            tables.execute(
                "CREATE TABLE IF NOT EXISTS credit_lines (id INTEGER PRIMARY KEY, account TEXT NOT NULL, "
                "at TEXT NOT NULL, kind TEXT NOT NULL, cents INTEGER NOT NULL, gift_cents INTEGER NOT NULL, "
                "note TEXT NOT NULL)"
            )
            # Each refund whose Credits are taken, until Stripe says it is made.
            tables.execute(
                "CREATE TABLE IF NOT EXISTS refunds_asked (key TEXT PRIMARY KEY, account TEXT NOT NULL, "
                "payment TEXT NOT NULL, cents INTEGER NOT NULL, asked_at TEXT NOT NULL)"
            )

    @asynccontextmanager
    async def refunding(self) -> AsyncIterator[None]:
        """Until the block ends, regularly has Stripe asked again for each refund it hasn't yet said is made."""
        asking = asyncio.create_task(self._refunding())
        try:
            yield
        finally:
            asking.cancel()

    async def _refunding(self) -> None:
        while True:
            try:
                await self.finish_refunds()
            except Exception:
                log.exception("Refunds failed; they are asked for again")
            await self._clock.sleep(REFUND_AGAIN_EVERY.total_seconds())

    def held(self, account: str) -> int:
        """The Credits `account` holds now, in cents."""
        return self._sums(account)[0]

    def has_a_record(self, account: str) -> bool:
        """Whether `account` has any line in the money record."""
        return bool(self._database.read("SELECT 1 FROM credit_lines WHERE account = ? LIMIT 1", account))

    def statement(self, account: str) -> Statement:
        """`account`'s money now, in words for its Phone."""
        refundable = sum(cents for _, cents, _ in self._refunds_due(account))
        refunded = self._refunded(account)
        return Statement(
            dollars(self.held(account)),
            dollars(refundable) if refundable > 0 else None,
            dollars(refunded) if refunded > 0 else None,
            self.receipts.hosted_by(account),
        )

    def worded(self, account: str) -> str:
        """`account`'s money now, in lines of words for the owner: its Credits, how many are Gifts, and each refund Stripe
        hasn't yet said is made."""
        held, gifts = self._sums(account)
        waiting = self._database.read("SELECT payment, cents, asked_at FROM refunds_asked WHERE account = ?", account)
        return f"{dollars(held)} of Credits, {dollars(gifts)} of them Gifts unspent.\n" + "".join(
            f"  Stripe hasn't confirmed a refund of {dollars(cents)} of payment {payment}, asked "
            f"{worded_day(datetime.fromisoformat(asked_at))}; it is asked again until it does.\n"
            for payment, cents, asked_at in waiting
        )

    def charge(self, session: HostedSession, used: TokensUsed | None) -> int:
        """Charges the Host of `session` for each minute begun of its GPU so far and Haiku's tokens `used`, or as charged
        before when None. Answers how many whole minutes more their Credits, which may go below 0, cover."""
        self._bring_to(session, (self._clock.now() - session.rented_at) // MINUTE + 1, used, ended_at=None)
        return self._minutes_left(session)

    def close(self, session: HostedSession, used: TokensUsed | None, ended_at: datetime) -> None:
        """Charges the Host of `session` as `charge` does, but until `ended_at`, and closes its bill for good. What was
        charged for after is paid back."""
        self._bring_to(session, max(1, math.ceil((ended_at - session.rented_at) / MINUTE)), used, ended_at=ended_at)

    def _bring_to(
        self, session: HostedSession, minutes: int, used: TokensUsed | None, *, ended_at: datetime | None
    ) -> None:
        """Brings what the Host of `session` has paid for it to its exact cost, and keeps its Bill."""
        with self._database.changing():
            before = self.receipts.kept(session.number)
            if before is not None and before.ended_at is not None:
                return
            if used is None:
                used = TokensUsed(0, 0) if before is None else TokensUsed(before.input_tokens, before.output_tokens)
            bill = billed(session, minutes, used)
            credits_before = self.held(session.host) if before is None else before.credits_before
            self._pay_in_all(session.host, session.number, "start_up", bill.start_up_cents)
            self._pay_in_all(session.host, session.number, "session", bill.session_cents)
            self._pay_in_all(session.host, session.number, "haiku", bill.haiku_cents)
            if ended_at is None:
                out_of_credits = self._minutes_left(session) < 1
            else:
                # As its last charge left them: what is paid back at the end doesn't change why it ended.
                out_of_credits = before is not None and before.out_of_credits
            self.receipts.keep(
                KeptBill(
                    **asdict(bill),
                    credits_before=credits_before,
                    credits_after=self.held(session.host),
                    out_of_credits=out_of_credits,
                    ended_at=None if ended_at is None else ended_at.isoformat(),
                )
            )

    def _pay_in_all(self, account: str, session: int, kind: LineKind, cents_owed: int) -> None:
        """Adds the line, if any is needed, that brings what `account` has paid for the `kind` of `session` to
        `cents_owed`. Gifts are spent first, and what is paid back goes to bought Credits first."""
        ((paid, paid_in_gifts),) = self._database.read(
            "SELECT -TOTAL(cents), -TOTAL(gift_cents) FROM credit_lines WHERE kind = ? AND note = ?", kind, str(session)
        )
        due = cents_owed - int(paid)
        if due == 0:
            return
        if due > 0:
            from_gifts = min(due, max(0, self._sums(account)[1]))
        else:
            from_gifts = min(0, due + int(paid) - int(paid_in_gifts))
        self._add(account, kind, -due, -from_gifts, str(session))

    def _minutes_left(self, session: HostedSession) -> int:
        """How many whole minutes more of the GPU of `session` its Host's Credits cover."""
        return max(0, math.floor(self.held(session.host) * 60 / (session.dollars_per_hour * 100)))

    def give_gift(self, account: str, cents: int, note: str) -> None:
        """Adds a Gift of `cents` to `account`'s Credits, with the owner's `note`."""
        self._add(account, "gift", cents, cents, note)

    def take_back_gift(self, account: str, cents: int, note: str) -> int:
        """Takes back up to `cents` of `account`'s unspent Gifts, never bought Credits, with the owner's `note`, and
        answers how many cents were taken back."""
        taken = min(cents, max(0, self._sums(account)[1]))
        if taken > 0:
            self._add(account, "gift_taken_back", -taken, -taken, note)
        return taken

    def short_of_starting(self, account: str, dollars_per_hour: Decimal) -> str | None:
        """Why `account` can't start a session on a GPU costing `dollars_per_hour`, in words for the Host, or None when
        its Credits cover its first minutes there and Haiku's."""
        needed = math.ceil(gpu_cents(dollars_per_hour, FIRST_MINUTES)) + HAIKU_ALLOWANCE_CENTS
        held = self.held(account)
        if held >= needed:
            return None
        return (
            f"Starting a session needs {dollars(needed)} of Credits, enough for its first {FIRST_MINUTES} minutes. You "
            f"have {dollars(held)}. Buy Credits to start one."
        )

    @property
    def buying_is_live(self) -> bool:
        """Whether Credits bought are paid with real money, so every Account may buy them."""
        return not self._stripe.test_mode

    def buy_offers(self) -> tuple[BuyOffer, ...]:
        """Every offer Buy makes: what is paid and the Credits it gets at Stripe's standard fee."""
        offers = []
        for paid in BUY_AMOUNTS:
            fee = int((paid * STANDARD_FEE_SHARE).quantize(Decimal(1), ROUND_HALF_UP)) + STANDARD_FEE_CENTS
            offers.append(BuyOffer(f"${paid // 100}", dollars(paid - fee - _cut(paid, fee))))
        return tuple(offers)

    @property
    def buy_terms(self) -> str:
        """What is taken from a payment before the rest becomes Credits, in words for the buyer."""
        return (
            f"Stripe takes {STANDARD_FEE_SHARE:.1%} and {dollars(STANDARD_FEE_CENTS)}, then Voicewell takes "
            f"{CUT_SHARE:.0%} of the rest."
        )

    @staticmethod
    def offers(offer: str) -> bool:
        """Whether `offer` is the place of an offer Buy makes."""
        return offer in _OFFERED

    async def checkout(self, account: str, offer: str) -> str:
        """The address of Stripe's Checkout page where `account` pays for the offer at the place `offer`, one Buy
        `offers`."""
        return await self._stripe.checkout(account, _OFFERED[offer])

    async def delivered_by_stripe(self, body: bytes, headers: Mapping[str, str]) -> None:
        """Adds the Credits a payment bought, once Stripe's delivery of `body` with `headers` confirms it: what was
        paid less Stripe's real fee and the Cut. A payment confirmed again adds nothing."""
        payment = await self._stripe.paid(body, headers)
        if payment is None:
            return
        cut = _cut(payment.paid_cents, payment.fee_cents)
        with self._database.changing() as tables:
            kept = tables.execute(
                "INSERT INTO payments VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                (payment.id, payment.account, payment.paid_cents, payment.fee_cents, cut),
            )
            if kept.rowcount == 1:
                note = (
                    f"paying {dollars(payment.paid_cents)}, less Stripe's fee of {dollars(payment.fee_cents)} and "
                    f"Voicewell's Cut of {dollars(cut)}"
                )
                # Bought Credits are no Gift; below zero, they cover the shortfall first, as every line adds up.
                self._add(payment.account, "bought", payment.paid_cents - payment.fee_cents - cut, 0, note)
        await self._database.keep_a_copy()

    def take_to_refund(self, account: str) -> None:
        """Takes all `account`'s unused bought Credits, never Gifts, for `finish_refunds` to refund. Taken before Stripe is
        asked, they are neither spent nor refunded again, whatever it answers."""
        with self._database.changing() as tables:
            for payment, cents, refunded in self._refunds_due(account):
                self._add(account, "refunded", -cents, 0, payment)
                # What was refunded of a payment before only grows, so no two of its refunds share a key.
                key = f"refund-{payment}-{refunded}"
                tables.execute(
                    "INSERT INTO refunds_asked VALUES (?, ?, ?, ?, ?)",
                    (key, account, payment, cents, self._clock.now().isoformat()),
                )

    async def finish_refunds(self) -> None:
        """Has Stripe make every refund it hasn't yet said is made. One that fails waits for the next call, and none is
        ever made twice."""
        refunds = self._database.read("SELECT key, payment, cents FROM refunds_asked")
        for key, payment, due in refunds:
            try:
                await self._stripe.refund(payment, due, key)
            except Exception:
                log.exception("Stripe didn't say a refund of %s was made; it is asked again", payment)
                continue
            with self._database.changing() as tables:
                tables.execute("DELETE FROM refunds_asked WHERE key = ?", (key,))
        if refunds:
            await self._database.keep_a_copy()

    def _refunded(self, account: str) -> int:
        """How much was taken from `account` to refund since it last bought Credits, in cents."""
        ((cents,),) = self._database.read(
            "SELECT -TOTAL(cents) FROM credit_lines WHERE account = ? AND kind = 'refunded' AND id > "
            "(SELECT MAX(id) FROM credit_lines WHERE account = ? AND kind = 'bought')",
            account,
            account,
        )
        return int(cents)

    def _refunds_due(self, account: str) -> list[tuple[str, int, int]]:
        """Each payment of `account`'s with bought Credits unspent, newest first: its id, how many cents of it are
        unspent, and how many were refunded before."""
        held, gifts = self._sums(account)
        purchases = self._database.read(
            "SELECT id, paid_cents - fee_cents - cut_cents, (SELECT -TOTAL(cents) FROM credit_lines "
            "WHERE kind = 'refunded' AND note = payments.id) FROM payments WHERE account = ? ORDER BY rowid DESC",
            account,
        )
        # Bought Credits are spent oldest first, so the newest purchases hold what is unspent.
        due = []
        left = max(0, held - gifts)
        for payment, credits, refunded in purchases:
            cents = min(left, credits - int(refunded))
            if cents > 0:
                due.append((str(payment), cents, int(refunded)))
                left -= cents
        return due

    def keep_as_deleted(self, account: str) -> None:
        """Keeps everything of `account`'s here as the DELETED record's, so nothing of it is found by its Google id
        again."""
        with self._database.changing() as tables:
            self.receipts.hand_over(account, to=DELETED)
            for table in ("credit_lines", "payments", "refunds_asked"):
                tables.execute(f"UPDATE {table} SET account = ? WHERE account = ?", (DELETED, account))

    def _sums(self, account: str) -> tuple[int, int]:
        """The Credits `account` holds, and how many of them are Gifts, in cents."""
        ((cents, gift_cents),) = self._database.read(
            "SELECT TOTAL(cents), TOTAL(gift_cents) FROM credit_lines WHERE account = ?", account
        )
        return int(cents), int(gift_cents)

    def _add(self, account: str, kind: LineKind, cents: int, gift_cents: int, note: str) -> None:
        with self._database.changing() as tables:
            tables.execute(
                "INSERT INTO credit_lines (account, at, kind, cents, gift_cents, note) VALUES (?, ?, ?, ?, ?, ?)",
                (account, self._clock.now().isoformat(), kind, cents, gift_cents, note),
            )


def _cut(paid_cents: int, fee_cents: int) -> int:
    """Voicewell's Cut of a payment of `paid_cents` from which Stripe took `fee_cents`, a half cent in the buyer's
    favour."""
    return int((CUT_SHARE * (paid_cents - fee_cents)).quantize(Decimal(1), ROUND_HALF_DOWN))
