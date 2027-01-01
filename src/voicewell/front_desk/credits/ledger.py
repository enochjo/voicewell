from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from voicewell.front_desk.credits.cents import NOTHING, Cents
from voicewell.front_desk.credits.stripe import Payment, PaymentId, RefundKey
from voicewell.front_desk.ids import SessionNumber
from voicewell.hosting.database import Database
from voicewell.hosting.groups import AccountId
from voicewell.shared.clock import Clock

__all__ = ["Held", "Ledger", "RefundTaken"]


@dataclass(frozen=True)
class Held:
    credits: Cents
    gifts: Cents


@dataclass(frozen=True)
class _Sums:
    cents: int
    gift_cents: int

    def held(self) -> Held:
        return Held(Cents(self.cents), Cents(self.gift_cents))


@dataclass(frozen=True)
class RefundTaken:
    key: RefundKey
    payment: PaymentId
    amount: Cents
    taken_at: datetime


@dataclass(frozen=True)
class _RefundRow:
    key: RefundKey
    account: AccountId
    payment: PaymentId
    cents: int
    taken_at: datetime

    def refund(self) -> RefundTaken:
        return RefundTaken(self.key, self.payment, Cents(self.cents), self.taken_at)


@dataclass(frozen=True)
class _Purchase:
    payment: PaymentId
    bought: int
    refunded: int


@dataclass(frozen=True)
class _RefundDue:
    payment: PaymentId
    amount: Cents
    key: RefundKey


class Ledger:
    def __init__(self, database: Database, clock: Clock) -> None:
        self._database = database
        self._clock = clock
        with database.changing() as tables:
            tables.execute(
                "CREATE TABLE IF NOT EXISTS payments (id TEXT PRIMARY KEY, account INTEGER NOT NULL, "
                "paid_cents INTEGER NOT NULL, fee_cents INTEGER NOT NULL, cut_cents INTEGER NOT NULL)"
            )
            tables.execute(
                "CREATE TABLE IF NOT EXISTS ledger (id INTEGER PRIMARY KEY, account INTEGER NOT NULL, "
                "at TEXT NOT NULL, kind TEXT NOT NULL, cents INTEGER NOT NULL, gift_cents INTEGER NOT NULL, "
                "session INTEGER, payment TEXT REFERENCES payments, note TEXT)"
            )
            tables.execute(
                "CREATE TABLE IF NOT EXISTS refunds_taken (key TEXT PRIMARY KEY, account INTEGER NOT NULL, "
                "payment TEXT NOT NULL REFERENCES payments, cents INTEGER NOT NULL, taken_at TEXT NOT NULL)"
            )
            tables.execute(
                "CREATE TABLE IF NOT EXISTS refunds_made (key TEXT PRIMARY KEY, account INTEGER NOT NULL, "
                "cents INTEGER NOT NULL, made_at TEXT NOT NULL)"
            )

    def held(self, account: AccountId) -> Held:
        (sums,) = self._database.read(
            "SELECT COALESCE(SUM(cents), 0) AS cents, COALESCE(SUM(gift_cents), 0) AS gift_cents FROM ledger "
            "WHERE account = ?",
            _Sums,
            account,
        )
        return sums.held()

    def give(self, account: AccountId, gift: Cents, note: str) -> None:
        self._add_gifts(account, "gift", gifts=gift, note=note)

    def take_back(self, account: AccountId, most: Cents, note: str) -> Cents:
        with self._database.changing():
            taken = min(most, self.held(account).gifts)
            if taken > NOTHING:
                self._add_gifts(account, "gift_taken_back", gifts=-taken, note=note)
        return taken

    def bring_to(self, account: AccountId, session: SessionNumber, cost: Cents) -> None:
        with self._database.changing() as tables:
            so_far = self._sums_of(session)
            due = cost + so_far.credits
            if due > NOTHING:
                from_gifts = min(due, self.held(account).gifts)
            else:
                paid_in_bought = so_far.gifts - so_far.credits
                from_gifts = min(NOTHING, due + paid_in_bought)
            if due != NOTHING:
                tables.execute(
                    "INSERT INTO ledger (account, at, kind, cents, gift_cents, session) "
                    "VALUES (?, ?, 'session', ?, ?, ?)",
                    account,
                    self._clock.now(),
                    -due.count,
                    -from_gifts.count,
                    session,
                )

    def add_purchase(self, payment: Payment) -> None:
        with self._database.changing() as tables:
            new = tables.execute(
                "INSERT INTO payments (id, account, paid_cents, fee_cents, cut_cents) VALUES (?, ?, ?, 0, ?) "
                "ON CONFLICT DO NOTHING",
                payment.id,
                payment.account,
                payment.paid.count,
                (payment.paid - payment.credits).count,
            )
            if new:
                self._add_for_payment(payment.account, "bought", amount=payment.credits, payment=payment.id)

    def refundable(self, account: AccountId) -> Cents:
        return sum((due.amount for due in self._refunds_due(account)), NOTHING)

    def on_its_way_back(self, account: AccountId, *, made_since: datetime) -> Cents:
        (cents,) = self._database.read(
            "SELECT COALESCE(SUM(cents), 0) FROM (SELECT cents FROM refunds_taken WHERE account = ? "
            "UNION ALL SELECT cents FROM refunds_made WHERE account = ? AND made_at > ?)",
            int,
            account,
            account,
            made_since,
        )
        return Cents(cents)

    def take_to_refund(self, account: AccountId) -> None:
        with self._database.changing() as tables:
            for due in self._refunds_due(account):
                self._add_for_payment(account, "refunded", amount=-due.amount, payment=due.payment)
                tables.execute(
                    "INSERT INTO refunds_taken VALUES (?, ?, ?, ?, ?)",
                    due.key,
                    account,
                    due.payment,
                    due.amount.count,
                    self._clock.now(),
                )

    def refunds_taken(self) -> list[RefundTaken]:
        return [row.refund() for row in self._database.read("SELECT * FROM refunds_taken ORDER BY rowid", _RefundRow)]

    def refunds_taken_from(self, account: AccountId) -> list[RefundTaken]:
        taken = "SELECT * FROM refunds_taken WHERE account = ? ORDER BY rowid"
        return [row.refund() for row in self._database.read(taken, _RefundRow, account)]

    def refund_made(self, key: RefundKey) -> None:
        with self._database.changing() as tables:
            tables.execute(
                "INSERT INTO refunds_made SELECT key, account, cents, ? FROM refunds_taken WHERE key = ?",
                self._clock.now(),
                key,
            )
            tables.execute("DELETE FROM refunds_taken WHERE key = ?", key)

    def _refunds_due(self, account: AccountId) -> list[_RefundDue]:
        purchases = self._database.read(
            "SELECT id AS payment, paid_cents - fee_cents - cut_cents AS bought, (SELECT -COALESCE(SUM(cents), 0) FROM ledger "
            "WHERE kind = 'refunded' AND payment = payments.id) AS refunded FROM payments WHERE account = ? ORDER BY rowid DESC",
            _Purchase,
            account,
        )
        held = self.held(account)
        left = held.credits - held.gifts
        due = []
        for one in purchases:
            amount = min(left, Cents(one.bought) - Cents(one.refunded))
            if amount > NOTHING:
                key = RefundKey(f"refund-{one.payment}-{one.refunded}")
                due.append(_RefundDue(one.payment, amount, key))
                left -= amount
        return due

    def _sums_of(self, session: SessionNumber) -> Held:
        (sums,) = self._database.read(
            "SELECT COALESCE(SUM(cents), 0) AS cents, COALESCE(SUM(gift_cents), 0) AS gift_cents FROM ledger "
            "WHERE session = ?",
            _Sums,
            session,
        )
        return sums.held()

    def _add_gifts(
        self, account: AccountId, kind: Literal["gift", "gift_taken_back"], *, gifts: Cents, note: str
    ) -> None:
        with self._database.changing() as tables:
            tables.execute(
                "INSERT INTO ledger (account, at, kind, cents, gift_cents, note) VALUES (?, ?, ?, ?, ?, ?)",
                account,
                self._clock.now(),
                kind,
                gifts.count,
                gifts.count,
                note,
            )

    def _add_for_payment(
        self, account: AccountId, kind: Literal["bought", "refunded"], *, amount: Cents, payment: PaymentId
    ) -> None:
        with self._database.changing() as tables:
            tables.execute(
                "INSERT INTO ledger (account, at, kind, cents, gift_cents, payment) VALUES (?, ?, ?, ?, 0, ?)",
                account,
                self._clock.now(),
                kind,
                amount.count,
                payment,
            )
