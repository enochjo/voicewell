import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from voicewell.front_desk.credits.stripe import Payment, PaymentId, RefundKey
from voicewell.front_desk.database import AccountId, Database, SessionNumber
from voicewell.shared.clock import Clock

__all__ = ["Held", "Ledger", "RefundTaken", "dollars"]

type _Kind = Literal["gift", "gift_taken_back", "bought", "session", "refunded"]


def dollars(cents: int) -> str:
    return f"{'-' if cents < 0 else ''}${abs(cents) // 100}.{abs(cents) % 100:02d}"


@dataclass(frozen=True)
class Held:
    cents: int
    gift_cents: int


@dataclass(frozen=True)
class _Line:
    kind: _Kind
    cents: int
    gift_cents: int
    session: SessionNumber | None
    payment: PaymentId | None
    note: str | None


@dataclass(frozen=True)
class RefundTaken:
    key: RefundKey
    payment: PaymentId
    cents: int
    taken_at: datetime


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

    def held(self, account: AccountId) -> Held:
        (sums,) = self._database.read(
            "SELECT COALESCE(SUM(cents), 0), COALESCE(SUM(gift_cents), 0) FROM ledger WHERE account = ?", account
        )
        return Held(*sums)

    def give(self, account: AccountId, cents: int, note: str) -> None:
        self._add(account, _Line("gift", cents, cents, session=None, payment=None, note=note))

    def take_back(self, account: AccountId, cents: int, note: str) -> int:
        with self._database.changing():
            taken = min(cents, self.held(account).gift_cents)
            if taken > 0:
                self._add(account, _Line("gift_taken_back", -taken, -taken, session=None, payment=None, note=note))
        return taken

    def bring_to(self, account: AccountId, session: SessionNumber, cents: int) -> None:
        with self._database.changing():
            so_far = self._sums_of(session)
            due = cents + so_far.cents
            if due > 0:
                from_gifts = min(due, self.held(account).gift_cents)
            else:
                paid_in_bought = so_far.gift_cents - so_far.cents
                from_gifts = min(0, due + paid_in_bought)
            if due != 0:
                self._add(account, _Line("session", -due, -from_gifts, session=session, payment=None, note=None))

    def add_purchase(self, payment: Payment, cut_cents: int) -> None:
        with self._database.changing() as tables:
            new = tables.execute(
                "INSERT INTO payments VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                (payment.id, payment.account, payment.paid_cents, payment.fee_cents, cut_cents),
            ).rowcount
            if new:
                bought = payment.paid_cents - payment.fee_cents - cut_cents
                line = _Line("bought", bought, 0, session=None, payment=payment.id, note=None)
                self._add(payment.account, line)

    def refundable(self, account: AccountId) -> int:
        return sum(cents for _payment, cents, _before in self._refunds_due(account))

    def refunded(self, account: AccountId) -> int:
        ((cents,),) = self._database.read(
            "SELECT -COALESCE(SUM(cents), 0) FROM ledger WHERE account = ? AND kind = 'refunded' AND id > "
            "(SELECT MAX(id) FROM ledger WHERE account = ? AND kind = 'bought')",
            account,
            account,
        )
        return int(cents)

    def take_to_refund(self, account: AccountId) -> None:
        with self._database.changing() as tables:
            for payment, cents, before in self._refunds_due(account):
                self._add(account, _Line("refunded", -cents, 0, session=None, payment=payment, note=None))
                tables.execute(
                    "INSERT INTO refunds_taken VALUES (?, ?, ?, ?, ?)",
                    (RefundKey(f"refund-{payment}-{before}"), account, payment, cents, self._clock.now().isoformat()),
                )

    def refunds_taken(self) -> list[RefundTaken]:
        return _as_refunds(self._database.read("SELECT * FROM refunds_taken ORDER BY rowid"))

    def refunds_taken_from(self, account: AccountId) -> list[RefundTaken]:
        return _as_refunds(self._database.read("SELECT * FROM refunds_taken WHERE account = ? ORDER BY rowid", account))

    def refund_made(self, key: RefundKey) -> None:
        with self._database.changing() as tables:
            tables.execute("DELETE FROM refunds_taken WHERE key = ?", (key,))

    def _refunds_due(self, account: AccountId) -> list[tuple[PaymentId, int, int]]:
        purchases = self._database.read(
            "SELECT id, paid_cents - fee_cents - cut_cents, (SELECT -COALESCE(SUM(cents), 0) FROM ledger "
            "WHERE kind = 'refunded' AND payment = payments.id) FROM payments WHERE account = ? ORDER BY rowid DESC",
            account,
        )
        held = self.held(account)
        left = held.cents - held.gift_cents
        due = []
        for payment, bought, before in purchases:
            cents = min(left, bought - before)
            if cents > 0:
                due.append((payment, cents, before))
                left -= cents
        return due

    def _sums_of(self, session: SessionNumber) -> Held:
        (sums,) = self._database.read(
            "SELECT COALESCE(SUM(cents), 0), COALESCE(SUM(gift_cents), 0) FROM ledger WHERE session = ?", session
        )
        return Held(*sums)

    def _add(self, account: AccountId, line: _Line) -> None:
        at = self._clock.now().isoformat()
        with self._database.changing() as tables:
            tables.execute(
                "INSERT INTO ledger (account, at, kind, cents, gift_cents, session, payment, note) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (account, at, line.kind, line.cents, line.gift_cents, line.session, line.payment, line.note),
            )


def _as_refunds(rows: Sequence[sqlite3.Row]) -> list[RefundTaken]:
    return [
        RefundTaken(row["key"], row["payment"], row["cents"], datetime.fromisoformat(row["taken_at"])) for row in rows
    ]
