from collections.abc import Sequence
from dataclasses import dataclass

from voicewell.front_desk.credits.refund_life import MadeByStripe, Refund, RefundKey, after, begun
from voicewell.front_desk.credits.stripe import Payment
from voicewell.front_desk.credits.tab_life import Due
from voicewell.front_desk.database import AccountId, Database, SessionNumber
from voicewell.shared.clock import Clock

__all__ = ["Held", "Ledger", "Refund"]


@dataclass(frozen=True)
class Held:
    cents: int
    gift_cents: int


@dataclass(frozen=True)
class _Gift:
    cents: int
    note: str


@dataclass(frozen=True)
class _GiftTakenBack:
    cents: int
    note: str


@dataclass(frozen=True)
class _Bought:
    cents: int
    payment: str


@dataclass(frozen=True)
class _SpentOn:
    session: SessionNumber
    cents: int
    gift_cents: int


@dataclass(frozen=True)
class _Refunded:
    cents: int
    payment: str


type _Line = _Gift | _GiftTakenBack | _Bought | _SpentOn | _Refunded


@dataclass(frozen=True)
class _Sums:
    in_all: int
    from_gifts: int


@dataclass(frozen=True)
class _RefundedSoFar:
    refunded: int


@dataclass(frozen=True)
class _Purchase:
    id: str
    bought: int
    refunded: int


@dataclass(frozen=True)
class _RefundsKey:
    key: RefundKey


@dataclass(frozen=True)
class _RefundDue:
    payment: str
    cents: int
    before: int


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
            _Sums,
            "SELECT COALESCE(SUM(cents), 0) AS in_all, COALESCE(SUM(gift_cents), 0) AS from_gifts FROM ledger "
            "WHERE account = ?",
            account,
        )
        return Held(sums.in_all, gift_cents=sums.from_gifts)

    def give(self, account: AccountId, cents: int, note: str) -> None:
        self._add(account, _Gift(cents, note))

    def take_back(self, account: AccountId, cents: int, note: str) -> int:
        with self._database.changing():
            taken = min(cents, self.held(account).gift_cents)
            if taken > 0:
                self._add(account, _GiftTakenBack(taken, note))
        return taken

    def bring_to(self, account: AccountId, session: SessionNumber, in_all: Due) -> None:
        with self._database.changing():
            so_far = self._sums_of(session)
            due = in_all.cents + so_far.cents
            if due > 0:
                from_gifts = min(due, self.held(account).gift_cents)
            else:
                paid_in_bought = so_far.gift_cents - so_far.cents
                from_gifts = min(0, due + paid_in_bought)
            if due != 0:
                self._add(account, _SpentOn(session, due, gift_cents=from_gifts))

    def add_purchase(self, payment: Payment, cut_cents: int) -> None:
        with self._database.changing() as tables:
            new = tables.execute(
                "INSERT INTO payments VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                (payment.id, payment.account, payment.paid_cents, payment.fee_cents, cut_cents),
            ).rowcount
            if new:
                bought = payment.paid_cents - payment.fee_cents - cut_cents
                self._add(payment.account, _Bought(bought, payment.id))

    def refundable(self, account: AccountId) -> int:
        return sum(due.cents for due in self._refunds_due(account))

    def refunded(self, account: AccountId) -> int:
        (refunded,) = self._database.read(
            _RefundedSoFar,
            "SELECT -COALESCE(SUM(cents), 0) AS refunded FROM ledger WHERE account = ? AND kind = 'refunded' AND id > "
            "(SELECT MAX(id) FROM ledger WHERE account = ? AND kind = 'bought')",
            account,
            account,
        )
        return refunded.refunded

    def take_to_refund(self, account: AccountId) -> None:
        with self._database.changing() as tables:
            for due in self._refunds_due(account):
                self._add(account, _Refunded(due.cents, due.payment))
                key = RefundKey(f"refund-{due.payment}-{due.before}")
                tables.execute(
                    "INSERT INTO refunds_taken VALUES (?, ?, ?, ?, ?)",
                    (key, account, due.payment, due.cents, self._clock.now().isoformat()),
                )

    def refunds_to_make(self) -> Sequence[RefundKey]:
        rows = self._database.read(_RefundsKey, "SELECT key FROM refunds_taken ORDER BY rowid")
        return tuple(row.key for row in rows)

    def refund_taken(self, key: RefundKey) -> Refund | None:
        taken = self._database.read(
            Refund, "SELECT key, payment, cents, taken_at FROM refunds_taken WHERE key = ?", key
        )
        return next(iter(taken), None)

    def refunds_taken_from(self, account: AccountId) -> Sequence[Refund]:
        return self._database.read(
            Refund,
            "SELECT key, payment, cents, taken_at FROM refunds_taken WHERE account = ? ORDER BY rowid",
            account,
        )

    def refund_made(self, key: RefundKey) -> None:
        with self._database.changing() as tables:
            taken = self.refund_taken(key)
            if taken is None:
                return
            if after(begun(taken), MadeByStripe()) is None:
                tables.execute("DELETE FROM refunds_taken WHERE key = ?", (key,))

    def _refunds_due(self, account: AccountId) -> Sequence[_RefundDue]:
        purchases = self._database.read(
            _Purchase,
            "SELECT id, paid_cents - fee_cents - cut_cents AS bought, (SELECT -COALESCE(SUM(cents), 0) FROM ledger "
            "WHERE kind = 'refunded' AND payment = payments.id) AS refunded FROM payments WHERE account = ? ORDER BY rowid DESC",
            account,
        )
        held = self.held(account)
        left = held.cents - held.gift_cents
        due = []
        for purchase in purchases:
            cents = min(left, purchase.bought - purchase.refunded)
            if cents > 0:
                due.append(_RefundDue(purchase.id, cents, before=purchase.refunded))
                left -= cents
        return due

    def _sums_of(self, session: SessionNumber) -> Held:
        (sums,) = self._database.read(
            _Sums,
            "SELECT COALESCE(SUM(cents), 0) AS in_all, COALESCE(SUM(gift_cents), 0) AS from_gifts FROM ledger "
            "WHERE session = ?",
            session,
        )
        return Held(sums.in_all, gift_cents=sums.from_gifts)

    def _add(self, account: AccountId, line: _Line) -> None:
        row = {"session": None, "payment": None, "note": None, **_as_row(line)}
        row |= {"account": account, "at": self._clock.now().isoformat()}
        with self._database.changing() as tables:
            tables.execute(
                "INSERT INTO ledger (account, at, kind, cents, gift_cents, session, payment, note) "
                "VALUES (:account, :at, :kind, :cents, :gift_cents, :session, :payment, :note)",
                row,
            )


def _as_row(line: _Line) -> dict[str, str | int | None]:
    match line:
        case _Gift(cents, note):
            return {"kind": "gift", "cents": cents, "gift_cents": cents, "note": note}
        case _GiftTakenBack(cents, note):
            return {"kind": "gift_taken_back", "cents": -cents, "gift_cents": -cents, "note": note}
        case _Bought(cents, payment):
            return {"kind": "bought", "cents": cents, "gift_cents": 0, "payment": payment}
        case _SpentOn(session, cents, gift_cents):
            return {"kind": "session", "cents": -cents, "gift_cents": -gift_cents, "session": session}
        case _Refunded(cents, payment):
            return {"kind": "refunded", "cents": -cents, "gift_cents": 0, "payment": payment}
