"""Credits: each Account's money, kept as a record of lines in whole cents that are only ever added to, never changed.
An Account's Credits are what its lines add up to, and never expire. Gift Credits are kept apart from bought ones."""

import asyncio
import math
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_DOWN, ROUND_HALF_UP, Decimal
from typing import Literal

from voicewell.anthropic import DOLLARS_PER_MILLION_INPUT, DOLLARS_PER_MILLION_OUTPUT, TokensUsed, cents
from voicewell.clock import Clock
from voicewell.credits.stripe import Stripe
from voicewell.front_desk_database import FrontDeskDatabase
from voicewell.phone_link import Receipt

__all__ = ["Credits", "GpuHeld", "dollars", "worded_day"]

# Whose money record the lines of every deleted Account are kept as, so the owner's accounts and Stripe's still add up.
# No Google id looks like it.
DELETED = "deleted"

# How many minutes of a GPU an Account's Credits must cover to start a session on it.
FIRST_MINUTES = 10
# What Haiku's translations in a session's first 10 minutes may cost, in US cents, on top of its GPU's. Guessed.
HAIKU_ALLOWANCE_CENTS = 10
# The length of the minute a session's GPU is charged by, each one begun charged whole.
MINUTE = timedelta(minutes=1)

# What Buy offers, in US cents.
BUY_AMOUNTS = (500, 1000, 2000, 5000)
# Each amount Buy offers, by its place among the offers, as a Phone names it.
_OFFERED = {str(place): cents for place, cents in enumerate(BUY_AMOUNTS)}
# Stripe's standard fee for a US card, which Buy's breakdown shows before paying (stripe.com/pricing).
STANDARD_FEE_SHARE = Decimal("0.029")
STANDARD_FEE_CENTS = 30
# Voicewell's Cut: its share of what is paid less Stripe's fee.
CUT_SHARE = Decimal("0.10")

# Every kind of line in the money record: a session's are its start-up minutes, its minutes once ready, and Haiku's.
type LineKind = Literal["gift", "gift_taken_back", "bought", "start_up", "session", "haiku", "refunded"]


@dataclass(frozen=True)
class GpuHeld:
    """A session's GPU: of the kind RunPod names `gpu`, costing `dollars_per_hour`, its disk included, rented at
    `rented_at`, its session first found ready at `ready_at`, if yet, and whether it was ended for lack of Credits."""

    gpu: str
    dollars_per_hour: Decimal
    rented_at: datetime
    ready_at: datetime | None
    out_of_credits: bool


@dataclass(frozen=True)
class _ReceiptRow:
    """One Receipt as its table keeps it, a field to a column: money in cents, but the exact prices, in dollars."""

    at: str
    gpu: str
    dollars_per_hour: str
    start_up_minutes: int
    session_minutes: int
    gpu_cents: int
    haiku_input_tokens: int
    haiku_output_tokens: int
    dollars_per_million_input: str
    dollars_per_million_output: str
    haiku_cents: int
    credits_before: int
    credits_after: int
    out_of_credits: int


def worded_day(moment: datetime) -> str:
    """The day of `moment`, as a person reads it, such as 1 Jan 2026."""
    return f"{moment.day} {moment:%b %Y}"


def dollars(cents: int) -> str:
    """`cents` as a person reads an amount of money, such as $5.00, or -$0.03 below nothing."""
    return f"{'-' if cents < 0 else ''}${abs(cents) // 100}.{abs(cents) % 100:02d}"


# How many of the most recent start-ups a session's start-up is expected to take as long as, and how long it is expected
# to take, in seconds, before any session has got ready.
RECENT_START_UPS = 10
DEFAULT_START_UP_SECONDS = 3 * 60


class Credits:
    """The money record of every Account, by its Google id, kept in `database`, each line timed by `clock`, with
    Credits bought through `stripe`."""

    def __init__(self, database: FrontDeskDatabase, clock: Clock, stripe: Stripe) -> None:
        self._database = database
        self._clock = clock
        self._stripe = stripe
        # Held while refunding, so two refunds at once never refund the same Credits twice.
        self._refunding = asyncio.Lock()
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
            # Each session's Receipt by the session's id, as charged so far; a session's charge lines note that id.
            tables.execute(
                "CREATE TABLE IF NOT EXISTS receipts (session INTEGER PRIMARY KEY, account TEXT NOT NULL, "
                "at TEXT NOT NULL, gpu TEXT NOT NULL, dollars_per_hour TEXT NOT NULL, "
                "start_up_minutes INTEGER NOT NULL, session_minutes INTEGER NOT NULL, gpu_cents INTEGER NOT NULL, "
                "haiku_input_tokens INTEGER NOT NULL, haiku_output_tokens INTEGER NOT NULL, "
                "dollars_per_million_input TEXT NOT NULL, dollars_per_million_output TEXT NOT NULL, "
                "haiku_cents INTEGER NOT NULL, credits_before INTEGER NOT NULL, credits_after INTEGER NOT NULL, "
                "out_of_credits INTEGER NOT NULL)"
            )

    def held(self, account: str) -> int:
        """The Credits `account` holds now, in cents."""
        return self._sums(account)[0]

    def gifts_unspent(self, account: str) -> int:
        """How many of the Credits `account` holds now are Gifts, in cents."""
        return self._sums(account)[1]

    def history(self, account: str) -> tuple[str, ...]:
        """Every line of `account`'s money record, newest first, each in words for a person, a session's charges
        summed into one line."""
        with self._database.changing() as tables:
            rows = tables.execute(
                "SELECT MIN(at), kind, SUM(cents), note FROM credit_lines WHERE account = ? "
                "GROUP BY CASE WHEN kind IN ('start_up', 'session', 'haiku') THEN kind || ' ' || note "
                "WHEN kind = 'refunded' THEN 'refunded ' || at ELSE id END "
                "ORDER BY MAX(id) DESC",
                (account,),
            ).fetchall()
        return tuple(_worded(at, kind, cents, note) for at, kind, cents, note in rows)

    def charge_gpu(self, account: str, session: int, held: GpuHeld) -> None:
        """Charges `account` for session `session`'s GPU `held`, still live, for each minute begun since renting."""
        elapsed = self._clock.now() - held.rented_at
        self._charge_minutes(account, session, held, elapsed // MINUTE + 1)

    def charge_gpu_ended(self, account: str, session: int, held: GpuHeld) -> None:
        """Charges `account` for session `session`'s GPU `held`, found ended now: its last minute begun is charged as
        found, though it ended up to a minute before."""
        self._charge_minutes(account, session, held, max(1, math.ceil((self._clock.now() - held.rented_at) / MINUTE)))

    def charge_haiku(self, account: str, session: int, used: TokensUsed) -> None:
        """Charges `account` for Haiku's tokens `used` so far in session `session`, its GPU charged first, at exact cost
        less what it paid before; Credits may go a few cents below 0."""
        with self._database.changing() as tables:
            before_cents, before_input, before_output = tables.execute(
                "SELECT haiku_cents, haiku_input_tokens, haiku_output_tokens FROM receipts WHERE session = ?",
                (session,),
            ).fetchone()
            haiku_cents = _whole_cents(cents(used))
            if haiku_cents < before_cents:
                return
            held = self._charged(tables, account, session, {"haiku": haiku_cents - before_cents})
            tables.execute(
                "UPDATE receipts SET haiku_input_tokens = ?, haiku_output_tokens = ?, haiku_cents = ?, "
                "credits_after = ? WHERE session = ?",
                (
                    max(used.input_tokens, before_input),
                    max(used.output_tokens, before_output),
                    haiku_cents,
                    held,
                    session,
                ),
            )

    def _charge_minutes(self, account: str, session: int, held: GpuHeld, minutes: int) -> None:
        """Charges `account` for `minutes` begun of session `session`'s GPU `held`, those before ready as start-up, at
        exact cost less what it paid before, Gifts first, keeping its Receipt."""
        with self._database.changing() as tables:
            before = tables.execute(
                "SELECT start_up_minutes, session_minutes, gpu_cents FROM receipts WHERE session = ?", (session,)
            ).fetchone()
            if before is None:
                held_now = self._sums_in(tables, account)[0]
                tables.execute(
                    "INSERT INTO receipts VALUES (?, ?, ?, ?, ?, 0, 0, 0, 0, 0, ?, ?, 0, ?, ?, 0)",
                    (
                        session,
                        account,
                        self._clock.now().isoformat(),
                        held.gpu,
                        str(held.dollars_per_hour),
                        str(DOLLARS_PER_MILLION_INPUT),
                        str(DOLLARS_PER_MILLION_OUTPUT),
                        held_now,
                        held_now,
                    ),
                )
                before = (0, 0, 0)
            before_start_up_minutes, before_session_minutes, before_gpu_cents = before
            # Minutes charged are never taken back, should a later look count fewer.
            minutes = max(minutes, before_start_up_minutes + before_session_minutes)
            start_up = (
                minutes
                if held.ready_at is None
                else min(minutes, max(1, math.ceil((held.ready_at - held.rented_at) / MINUTE)))
            )
            start_up_cents = _whole_cents(held.dollars_per_hour * 100 * start_up / 60)
            gpu_cents = _whole_cents(held.dollars_per_hour * 100 * minutes / 60)
            before_start_up_cents = _whole_cents(held.dollars_per_hour * 100 * before_start_up_minutes / 60)
            before_session_cents = before_gpu_cents - before_start_up_cents
            credits_after = self._charged(
                tables,
                account,
                session,
                {
                    "start_up": start_up_cents - before_start_up_cents,
                    "session": gpu_cents - start_up_cents - before_session_cents,
                },
            )
            tables.execute(
                "UPDATE receipts SET start_up_minutes = ?, session_minutes = ?, gpu_cents = ?, credits_after = ?, "
                "out_of_credits = ? WHERE session = ?",
                (start_up, minutes - start_up, gpu_cents, credits_after, held.out_of_credits, session),
            )

    def _charged(self, tables: sqlite3.Connection, account: str, session: int, due: Mapping[LineKind, int]) -> int:
        """Adds a line charging `account` each amount `due` of session `session`, by its kind, Gifts first, and answers
        the Credits it holds after."""
        held, gifts = self._sums_in(tables, account)
        gifts = max(0, gifts)
        now = self._clock.now().isoformat()
        for kind, cents_due in due.items():
            if cents_due > 0:
                from_gifts = min(cents_due, gifts)
                self._line(tables, account, kind, -cents_due, -from_gifts, str(session), now)
                gifts -= from_gifts
                held -= cents_due
        return held

    def minutes_left(self, account: str, dollars_per_hour: Decimal) -> int:
        """How many whole minutes more of a GPU costing `dollars_per_hour` `account`'s Credits cover."""
        return max(0, math.floor(self.held(account) * 60 / (dollars_per_hour * 100)))

    def receipts(self, account: str) -> tuple[Receipt, ...]:
        """Every Receipt of the sessions `account` hosted, newest first, figure by figure."""
        return tuple(_receipt(row) for row in self._receipt_rows("account = ?", account))

    def receipt(self, session: int) -> Receipt | None:
        """The Receipt of session number `session` so far, figure by figure, or None until it is first charged."""
        return next((_receipt(row) for row in self._receipt_rows("session = ?", session)), None)

    def worded_receipts(self, account: str) -> tuple[str, ...]:
        """Every Receipt of the sessions `account` hosted, newest first, each in lines of words for the owner."""
        return tuple(_worded_receipt(row) for row in self._receipt_rows("account = ?", account))

    def _receipt_rows(self, where: Literal["account = ?", "session = ?"], value: str | int) -> list[_ReceiptRow]:
        with self._database.changing() as tables:
            rows = tables.execute(
                "SELECT at, gpu, dollars_per_hour, start_up_minutes, session_minutes, gpu_cents, haiku_input_tokens, "
                "haiku_output_tokens, dollars_per_million_input, dollars_per_million_output, haiku_cents, "
                f"credits_before, credits_after, out_of_credits FROM receipts WHERE {where} ORDER BY session DESC",
                (value,),
            ).fetchall()
        return [_ReceiptRow(*row) for row in rows]

    def expected_start_up_seconds(self) -> int:
        """How long a session's start-up is expected to take, in seconds: the average of the last RECENT_START_UPS
        Receipts' start-ups of sessions that got ready, else DEFAULT_START_UP_SECONDS."""
        # A Receipt counts each start-up minute begun, on average half a minute more than it took.
        with self._database.changing() as tables:
            (average,) = tables.execute(
                "SELECT AVG(start_up_minutes) FROM (SELECT start_up_minutes FROM receipts WHERE session_minutes > 0 "
                "ORDER BY session DESC LIMIT ?)",
                (RECENT_START_UPS,),
            ).fetchone()
        return DEFAULT_START_UP_SECONDS if average is None else round(average * 60 - 30)

    def give_gift(self, account: str, cents: int, note: str) -> None:
        """Adds a Gift of `cents` to `account`'s Credits, with the owner's `note`."""
        self._add(account, "gift", cents, cents, note)

    def take_back_gift(self, account: str, cents: int, note: str) -> int:
        """Takes back up to `cents` of `account`'s unspent Gifts, never bought Credits, with the owner's `note`, and
        answers how many cents were taken back."""
        taken = min(cents, max(0, self.gifts_unspent(account)))
        if taken > 0:
            self._add(account, "gift_taken_back", -taken, -taken, note)
        return taken

    def short_of_starting(self, account: str, dollars_per_hour: Decimal) -> str | None:
        """Why `account` can't start a session on a GPU costing `dollars_per_hour`, in words for the Host, or None when
        its Credits cover that GPU's first 10 minutes and Haiku's."""
        needed = math.ceil(dollars_per_hour * 100 * FIRST_MINUTES / 60) + HAIKU_ALLOWANCE_CENTS
        held = self.held(account)
        if held >= needed:
            return None
        return (
            f"Starting a session needs {dollars(needed)} of Credits, enough for its first 10 minutes. You have "
            f"{dollars(held)}. Buy Credits to start one."
        )

    @property
    def buying_is_live(self) -> bool:
        """Whether Credits bought are paid with real money, so every Account may buy them."""
        return not self._stripe.test_mode

    def buy_offers(self) -> tuple[str, ...]:
        """Every offer Buy makes, in words for the buyer: what is paid and what it gets at Stripe's standard fee."""
        offers = []
        for paid in BUY_AMOUNTS:
            fee = int((paid * STANDARD_FEE_SHARE).quantize(Decimal(1), ROUND_HALF_UP)) + STANDARD_FEE_CENTS
            cut = _cut(paid, fee)
            offers.append(
                f"You pay {dollars(paid)}, Stripe takes {dollars(fee)}, Voicewell takes {dollars(cut)}, you get "
                f"{dollars(paid - fee - cut)}."
            )
        return tuple(offers)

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
                self._line(
                    tables,
                    payment.account,
                    "bought",
                    payment.paid_cents - payment.fee_cents - cut,
                    0,
                    note,
                    self._clock.now().isoformat(),
                )

    async def refund(self, account: str) -> str:
        """Refunds all `account`'s unused bought Credits, never Gifts, to the cards they were paid with, each purchase,
        newest first, what is unspent of it; and answers what was refunded in words for the Account's Phone."""
        async with self._refunding:
            due = self._refunds_due(account)
            at = self._clock.now().isoformat()
            for payment, cents, refunded in due:
                # Keyed by what was refunded of it before, so asking again after a failure refunds it once.
                await self._stripe.refund(payment, cents, f"refund-{payment}-{refunded}")
                with self._database.changing() as tables:
                    self._line(tables, account, "refunded", -cents, 0, payment, at)
        if not due:
            return "You have no unused bought Credits to refund. Gifts are never refunded."
        paid_back = sum(cents for _, cents, _ in due)
        return f"{dollars(paid_back)} is on its way back to the card you paid with. Gifts are never refunded."

    def refundable(self, account: str) -> int:
        """How much `refund` would pay `account` back now, in cents."""
        return sum(cents for _, cents, _ in self._refunds_due(account))

    def _refunds_due(self, account: str) -> list[tuple[str, int, int]]:
        """Each payment of `account`'s with bought Credits unspent, newest first: its id, how many cents of it are
        unspent, and how many were refunded before."""
        with self._database.changing() as tables:
            (bought,) = tables.execute(
                "SELECT TOTAL(cents - gift_cents) FROM credit_lines WHERE account = ?", (account,)
            ).fetchone()
            purchases = tables.execute(
                "SELECT id, paid_cents - fee_cents - cut_cents, (SELECT -TOTAL(cents) FROM credit_lines "
                "WHERE kind = 'refunded' AND note = payments.id) FROM payments WHERE account = ? "
                "ORDER BY rowid DESC",
                (account,),
            ).fetchall()
        # Bought Credits are spent oldest first, so the newest purchases hold what is unspent.
        due = []
        left = max(0, int(bought))
        for payment, credits, refunded in purchases:
            cents = min(left, credits - int(refunded))
            if cents > 0:
                due.append((str(payment), cents, int(refunded)))
                left -= cents
        return due

    def keep_as_deleted(self, account: str) -> None:
        """Keeps `account`'s whole money record, its Receipts and payments as the DELETED record's, so nothing of it is
        found by its Google id again."""
        with self._database.changing() as tables:
            for table in ("credit_lines", "receipts", "payments"):
                tables.execute(f"UPDATE {table} SET account = ? WHERE account = ?", (DELETED, account))

    def _sums(self, account: str) -> tuple[int, int]:
        with self._database.changing() as tables:
            return self._sums_in(tables, account)

    @staticmethod
    def _sums_in(tables: sqlite3.Connection, account: str) -> tuple[int, int]:
        """The Credits `account` holds, and how many of them are Gifts, in cents, as `tables` hold them."""
        cents, gift_cents = tables.execute(
            "SELECT TOTAL(cents), TOTAL(gift_cents) FROM credit_lines WHERE account = ?", (account,)
        ).fetchone()
        return int(cents), int(gift_cents)

    def _add(self, account: str, kind: LineKind, cents: int, gift_cents: int, note: str) -> None:
        with self._database.changing() as tables:
            self._line(tables, account, kind, cents, gift_cents, note, self._clock.now().isoformat())

    @staticmethod
    def _line(
        tables: sqlite3.Connection, account: str, kind: LineKind, cents: int, gift_cents: int, note: str, at: str
    ) -> None:
        tables.execute(
            "INSERT INTO credit_lines (account, at, kind, cents, gift_cents, note) VALUES (?, ?, ?, ?, ?, ?)",
            (account, at, kind, cents, gift_cents, note),
        )


def _whole_cents(exact: Decimal) -> int:
    """`exact`, an amount in cents, rounded to whole cents, a half cent up."""
    return int(exact.quantize(Decimal(1), ROUND_HALF_UP))


def _cut(paid_cents: int, fee_cents: int) -> int:
    """Voicewell's Cut of a payment of `paid_cents` from which Stripe took `fee_cents`, a half cent in the buyer's
    favour."""
    return int((CUT_SHARE * (paid_cents - fee_cents)).quantize(Decimal(1), ROUND_HALF_DOWN))


def _worded(at: str, kind: LineKind, cents: int, note: str) -> str:
    """One line of the money record in words, such as "1 Jan 2026: a Gift of $5.00, for testing"."""
    day = worded_day(datetime.fromisoformat(at))
    match kind:
        case "gift":
            return f"{day}: a Gift of {dollars(cents)}, {note}"
        case "gift_taken_back":
            return f"{day}: {dollars(-cents)} of Gifts taken back, {note}"
        case "bought":
            return f"{day}: bought {dollars(cents)} of Credits, {note}"
        case "start_up":
            return f"{day}: {dollars(-cents)} for a session's start-up"
        case "session":
            return f"{day}: {dollars(-cents)} for a session's minutes"
        case "haiku":
            return f"{day}: {dollars(-cents)} for a session's translations by Haiku"
        case "refunded":
            return f"{day}: {dollars(-cents)} of bought Credits refunded to the card paid with"


def _receipt(row: _ReceiptRow) -> Receipt:
    """`row` figure by figure, each short enough for one line on a phone; the tokens Haiku was charged for are only in
    the owner's list."""
    day = datetime.fromisoformat(row.at)
    return Receipt(
        date=f"{day:%a} {day.day} {day:%b}",
        # Every GPU RunPod rents is NVIDIA's, so its maker's name says nothing.
        computer=f"{row.gpu.removeprefix('NVIDIA ')} · {_hourly(row.dollars_per_hour)}/hour",
        start_up=f"{row.start_up_minutes} min",
        session=f"{row.session_minutes} min",
        computer_cost=dollars(row.gpu_cents),
        translation_cost=dollars(row.haiku_cents),
        total=dollars(row.gpu_cents + row.haiku_cents),
        credits_before=dollars(row.credits_before),
        credits_after=dollars(row.credits_after),
        out_of_credits=bool(row.out_of_credits),
    )


def _worded_receipt(row: _ReceiptRow) -> str:
    """`row` in lines of words for the owner."""
    lines = [
        f"{worded_day(datetime.fromisoformat(row.at))}, {row.gpu} at {_hourly(row.dollars_per_hour)} an hour",
        f"Start-up: {_minutes(row.start_up_minutes)}",
        f"Session: {_minutes(row.session_minutes)}",
        f"GPU cost: {dollars(row.gpu_cents)}",
        f"Haiku input: {row.haiku_input_tokens:,} tokens at ${row.dollars_per_million_input} per million",
        f"Haiku output: {row.haiku_output_tokens:,} tokens at ${row.dollars_per_million_output} per million",
        f"Haiku cost: {dollars(row.haiku_cents)}",
        f"Total: {dollars(row.gpu_cents + row.haiku_cents)}",
        f"Credits before: {dollars(row.credits_before)}",
        f"Credits after: {dollars(row.credits_after)}",
    ]
    if row.out_of_credits:
        lines.append("Ended because the Host's Credits ran out.")
    return "\n".join(lines)


def _hourly(dollars_per_hour: str) -> str:
    """The exact price a Receipt keeps, as a person reads it: to the cent."""
    return dollars(_whole_cents(Decimal(dollars_per_hour) * 100))


def _minutes(minutes: int) -> str:
    return f"{minutes} minute" if minutes == 1 else f"{minutes} minutes"
