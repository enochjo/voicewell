"""The ledger: every Account's money, as lines of whole cents that are only ever added to. Gifts are kept apart from
bought Credits in each line, so what may be refunded is always known."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from voicewell.front_desk.credits.stripe import Payment
from voicewell.front_desk.database import AccountId, Database, SessionNumber
from voicewell.shared.clock import Clock

__all__ = ["Held", "Ledger", "RefundTaken", "dollars"]

type _Kind = Literal["gift", "gift_taken_back", "bought", "session", "refunded"]


def dollars(cents: int) -> str:
    """`cents` as a person reads an amount of money, such as $5.00, or -$0.03 below nothing."""
    return f"{'-' if cents < 0 else ''}${abs(cents) // 100}.{abs(cents) % 100:02d}"


@dataclass(frozen=True)
class Held:
    """What an Account holds: all its `cents` of Credits, and how many of them are Gifts. Bought ones alone may go below
    nothing."""

    cents: int
    gift_cents: int


@dataclass(frozen=True)
class RefundTaken:
    """A refund whose Credits have left their Account, until Stripe says it is made. No two share a `key`."""

    key: str
    payment: str
    cents: int
    taken_at: datetime


class Ledger:
    """The ledger kept in `database`, each line timed by `clock`."""

    def __init__(self, database: Database, clock: Clock) -> None:
        self._database = database
        self._clock = clock
        with database.changing() as tables:
            tables.execute(
                "CREATE TABLE IF NOT EXISTS payments (id TEXT PRIMARY KEY, account INTEGER NOT NULL, "
                "paid_cents INTEGER NOT NULL, fee_cents INTEGER NOT NULL, cut_cents INTEGER NOT NULL)"
            )
            # `session` is on a session's lines, `payment` on a purchase's and a refund's, and `note` on a Gift's.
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
        """What `account` holds now."""
        return self._sum("account = ?", account)

    def give(self, account: AccountId, cents: int, note: str) -> None:
        """Adds a Gift."""
        self._add(account, "gift", cents, cents, note=note)

    def take_back(self, account: AccountId, cents: int, note: str) -> int:
        """Takes up to `cents` of unspent Gifts, and answers how many."""
        with self._database.changing():
            taken = min(cents, self.held(account).gift_cents)
            if taken > 0:
                self._add(account, "gift_taken_back", -taken, -taken, note=note)
        return taken

    def bring_to(self, account: AccountId, session: SessionNumber, cents: int) -> None:
        """Makes `cents` all that `account` has paid for `session`, whatever it paid before. Gifts are spent first, and what
        is paid back goes to bought Credits first."""
        with self._database.changing():
            so_far = self._sum("session = ?", session)
            due = cents + so_far.cents
            if due > 0:
                from_gifts = min(due, self.held(account).gift_cents)
            else:
                paid_in_bought = so_far.gift_cents - so_far.cents
                from_gifts = min(0, due + paid_in_bought)
            if due != 0:
                self._add(account, "session", -due, -from_gifts, session=session)

    def add_purchase(self, payment: Payment, cut_cents: int) -> None:
        """Adds the Credits `payment` buys: what is left after Stripe's fee and `cut_cents`. Added before, it adds nothing."""
        with self._database.changing() as tables:
            new = tables.execute(
                "INSERT INTO payments VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                (payment.id, payment.account, payment.paid_cents, payment.fee_cents, cut_cents),
            ).rowcount
            if new:
                credits = payment.paid_cents - payment.fee_cents - cut_cents
                self._add(payment.account, "bought", credits, 0, payment=payment.id)

    def refundable(self, account: AccountId) -> int:
        """How many cents `take_to_refund` would take now."""
        return sum(cents for _payment, cents, _before in self._refunds_due(account))

    def refunded(self, account: AccountId) -> int:
        """How many cents were taken to refund since `account` last bought Credits."""
        ((cents,),) = self._database.read(
            "SELECT -COALESCE(SUM(cents), 0) FROM ledger WHERE account = ? AND kind = 'refunded' AND id > "
            "(SELECT MAX(id) FROM ledger WHERE account = ? AND kind = 'bought')",
            account,
            account,
        )
        return int(cents)

    def take_to_refund(self, account: AccountId) -> None:
        """Takes all unspent bought Credits. Taken before Stripe is asked, they are neither spent nor refunded again,
        whatever it answers."""
        with self._database.changing() as tables:
            for payment, cents, before in self._refunds_due(account):
                self._add(account, "refunded", -cents, 0, payment=payment)
                tables.execute(
                    "INSERT INTO refunds_taken VALUES (?, ?, ?, ?, ?)",
                    # What was refunded of a payment before only grows, so no two of its refunds share a key.
                    (f"refund-{payment}-{before}", account, payment, cents, self._clock.now().isoformat()),
                )

    def refunds_taken(self, account: AccountId | None = None) -> list[RefundTaken]:
        """Every refund Stripe hasn't said is made, of `account` alone if given, oldest first."""
        return [
            RefundTaken(key, payment, cents, datetime.fromisoformat(taken_at))
            for key, of, payment, cents, taken_at in self._database.read("SELECT * FROM refunds_taken ORDER BY rowid")
            if account in (None, of)
        ]

    def refund_made(self, key: str) -> None:
        """Notes that Stripe says the refund with `key` is made."""
        with self._database.changing() as tables:
            tables.execute("DELETE FROM refunds_taken WHERE key = ?", (key,))

    def _refunds_due(self, account: AccountId) -> list[tuple[str, int, int]]:
        """Each payment of `account`'s with Credits unspent, newest first: its id, how many cents of it are unspent, and how
        many were refunded before."""
        purchases = self._database.read(
            "SELECT id, paid_cents - fee_cents - cut_cents, (SELECT -COALESCE(SUM(cents), 0) FROM ledger "
            "WHERE kind = 'refunded' AND payment = payments.id) FROM payments WHERE account = ? ORDER BY rowid DESC",
            account,
        )
        held = self.held(account)
        # Bought Credits are spent oldest first, so the newest purchases hold what is unspent.
        left = held.cents - held.gift_cents
        due = []
        for payment, credits, before in purchases:
            cents = min(left, credits - before)
            if cents > 0:
                due.append((payment, cents, before))
                left -= cents
        return due

    def _sum(self, condition: str, value: int) -> Held:
        ((cents, gift_cents),) = self._database.read(
            f"SELECT COALESCE(SUM(cents), 0), COALESCE(SUM(gift_cents), 0) FROM ledger WHERE {condition}", value
        )
        return Held(cents, gift_cents)

    def _add(
        self,
        account: AccountId,
        kind: _Kind,
        cents: int,
        gift_cents: int,
        *,
        session: SessionNumber | None = None,
        payment: str | None = None,
        note: str | None = None,
    ) -> None:
        with self._database.changing() as tables:
            tables.execute(
                "INSERT INTO ledger (account, at, kind, cents, gift_cents, session, payment, note) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (account, self._clock.now().isoformat(), kind, cents, gift_cents, session, payment, note),
            )
