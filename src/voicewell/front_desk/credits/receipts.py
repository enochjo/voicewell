"""Receipts: what each session cost its Host, worked out, kept, and shown figure by figure or in words."""

import math
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from voicewell.front_desk.credits.wording import dollars, worded_day
from voicewell.front_desk.database import FrontDeskDatabase
from voicewell.shared.anthropic import (
    DOLLARS_PER_MILLION_INPUT,
    DOLLARS_PER_MILLION_OUTPUT,
    MODEL_NAME,
    TokensUsed,
    cents,
)
from voicewell.shared.phone_link import Receipt

__all__ = ["MINUTE", "Bill", "HostedSession", "Receipts", "billed", "gpu_cents"]

# The length of the minute a session's GPU is charged by, each one begun charged whole.
MINUTE = timedelta(minutes=1)
# How many of the most recent start-ups a session's start-up is expected to take as long as, and how long it is expected
# to take, in seconds, before any session has got ready.
RECENT_START_UPS = 10
DEFAULT_START_UP_SECONDS = 3 * 60


@dataclass(frozen=True)
class HostedSession:
    """A session as its `host` pays for it, by its number: held for the Group named `group` on a GPU of the kind RunPod
    names `card`, costing `dollars_per_hour`, its disk included, and first found ready at `ready_at`, if yet."""

    number: int
    host: str
    group: str
    card: str
    dollars_per_hour: Decimal
    rented_at: datetime
    ready_at: datetime | None


@dataclass(frozen=True)
class Bill:
    """What a session costs its Host, kept a field to a column: money in whole cents, but the exact prices, in dollars.
    Its GPU's minutes before it was ready are its start-up's."""

    session: int
    account: str
    group_name: str
    card: str
    dollars_per_hour: str
    rented_at: str
    start_up_minutes: int
    start_up_cents: int
    session_minutes: int
    session_cents: int
    translator: str
    input_tokens: int
    dollars_per_million_input: str
    output_tokens: int
    dollars_per_million_output: str
    haiku_cents: int


def billed(session: HostedSession, minutes: int, haiku_used: TokensUsed) -> Bill:
    """The Bill of `session` after `minutes` of its GPU and Haiku's tokens `haiku_used`."""
    start_up = minutes
    if session.ready_at is not None:
        start_up = min(minutes, max(1, math.ceil((session.ready_at - session.rented_at) / MINUTE)))
    start_up_cents = _whole_cents(gpu_cents(session.dollars_per_hour, start_up))
    return Bill(
        session=session.number,
        account=session.host,
        group_name=session.group,
        card=session.card,
        dollars_per_hour=str(session.dollars_per_hour),
        rented_at=session.rented_at.isoformat(),
        start_up_minutes=start_up,
        start_up_cents=start_up_cents,
        session_minutes=minutes - start_up,
        # The rest of the whole, so the two parts never round to a cent more than the GPU cost.
        session_cents=_whole_cents(gpu_cents(session.dollars_per_hour, minutes)) - start_up_cents,
        translator=MODEL_NAME,
        input_tokens=haiku_used.input_tokens,
        dollars_per_million_input=str(DOLLARS_PER_MILLION_INPUT),
        output_tokens=haiku_used.output_tokens,
        dollars_per_million_output=str(DOLLARS_PER_MILLION_OUTPUT),
        haiku_cents=_whole_cents(cents(haiku_used)),
    )


def gpu_cents(dollars_per_hour: Decimal, minutes: int) -> Decimal:
    """What `minutes` of a GPU costing `dollars_per_hour` cost, in cents, exactly."""
    return dollars_per_hour * 100 * minutes / 60


@dataclass(frozen=True)
class KeptBill(Bill):
    """A Bill as last charged, with the Credits its Host held before the first charge and after the last, whether they ran
    out, and when its session ended, once it is closed for good."""

    credits_before: int
    credits_after: int
    out_of_credits: bool
    ended_at: str | None


_COLUMNS = tuple(field.name for field in fields(KeptBill))


class Receipts:
    """Every session's Bill, by the session's number, in `database`. Its Receipt is shown only once it is closed, and
    never changes after."""

    def __init__(self, database: FrontDeskDatabase) -> None:
        self._database = database
        with database.changing() as tables:
            tables.execute(
                "CREATE TABLE IF NOT EXISTS receipts (session INTEGER PRIMARY KEY, account TEXT NOT NULL, "
                "group_name TEXT NOT NULL, card TEXT NOT NULL, dollars_per_hour TEXT NOT NULL, "
                "rented_at TEXT NOT NULL, start_up_minutes INTEGER NOT NULL, start_up_cents INTEGER NOT NULL, "
                "session_minutes INTEGER NOT NULL, session_cents INTEGER NOT NULL, translator TEXT NOT NULL, "
                "input_tokens INTEGER NOT NULL, dollars_per_million_input TEXT NOT NULL, "
                "output_tokens INTEGER NOT NULL, dollars_per_million_output TEXT NOT NULL, "
                "haiku_cents INTEGER NOT NULL, credits_before INTEGER NOT NULL, credits_after INTEGER NOT NULL, "
                "out_of_credits INTEGER NOT NULL, ended_at TEXT)"
            )

    def keep(self, bill: KeptBill) -> None:
        """Keeps `bill` in place of the one kept for its session before."""
        with self._database.changing() as tables:
            tables.execute(
                f"INSERT OR REPLACE INTO receipts ({', '.join(_COLUMNS)}) VALUES ({', '.join('?' * len(_COLUMNS))})",
                tuple(asdict(bill).values()),
            )

    def kept(self, session: int) -> KeptBill | None:
        """The Bill of `session` as last charged, or None before the first charge."""
        return next(iter(self._where("session = ?", session)), None)

    def of(self, session: int) -> Receipt | None:
        """The Receipt of `session`, or None until its bill is closed."""
        return next((_shown(bill) for bill in self._where("session = ? AND ended_at IS NOT NULL", session)), None)

    def hosted_by(self, account: str) -> tuple[Receipt, ...]:
        """The Receipt of every session `account` hosted that has ended, newest first."""
        return tuple(_shown(bill) for bill in self._where("account = ? AND ended_at IS NOT NULL", account))

    def worded(self, account: str) -> tuple[str, ...]:
        """The same Receipts as `hosted_by`, each in lines of words for the owner."""
        return tuple(_worded(bill) for bill in self._where("account = ? AND ended_at IS NOT NULL", account))

    def _where(self, condition: str, value: str | int) -> list[KeptBill]:
        rows = self._database.read(
            f"SELECT {', '.join(_COLUMNS)} FROM receipts WHERE {condition} ORDER BY session DESC", value
        )
        return [KeptBill(**dict(row)) for row in rows]

    def expected_start_up_seconds(self) -> int:
        """How long a session's start-up is expected to take, in seconds, going by the most recent ones."""
        ((average,),) = self._database.read(
            "SELECT AVG(start_up_minutes) FROM (SELECT start_up_minutes FROM receipts WHERE session_minutes > 0 "
            "ORDER BY session DESC LIMIT ?)",
            RECENT_START_UPS,
        )
        # A Receipt counts each start-up minute begun, on average half a minute more than it took.
        return DEFAULT_START_UP_SECONDS if average is None else round(average * 60 - 30)

    def hand_over(self, account: str, to: str) -> None:
        """Makes every Receipt of `account`'s one of `to`'s."""
        with self._database.changing() as tables:
            tables.execute("UPDATE receipts SET account = ? WHERE account = ?", (to, account))


def _whole_cents(exact: Decimal) -> int:
    """`exact`, an amount in cents, rounded to whole cents, a half cent up."""
    return int(exact.quantize(Decimal(1), ROUND_HALF_UP))


def _shown(bill: KeptBill) -> Receipt:
    assert bill.ended_at is not None, "only a closed Bill is shown"
    return Receipt(
        group=bill.group_name,
        started_at=_to_the_second(bill.rented_at),
        ended_at=_to_the_second(bill.ended_at),
        # Every GPU RunPod rents is NVIDIA's, so its maker's name says nothing.
        graphics_card=bill.card.removeprefix("NVIDIA "),
        hourly_price=_hourly(bill.dollars_per_hour),
        start_up_minutes=bill.start_up_minutes,
        start_up_cost=dollars(bill.start_up_cents),
        session_minutes=bill.session_minutes,
        session_cost=dollars(bill.session_cents),
        translator=bill.translator,
        input_tokens=bill.input_tokens,
        input_price=f"${bill.dollars_per_million_input}",
        output_tokens=bill.output_tokens,
        output_price=f"${bill.dollars_per_million_output}",
        translation_cost=dollars(bill.haiku_cents),
        total=_total(bill),
        credits_before=dollars(bill.credits_before),
        credits_after=dollars(bill.credits_after),
        out_of_credits=bool(bill.out_of_credits),
    )


def _worded(bill: KeptBill) -> str:
    lines = [
        f"{worded_day(datetime.fromisoformat(bill.rented_at))}, {bill.card} at {_hourly(bill.dollars_per_hour)} an hour",
        f"Start-up: {_minutes(bill.start_up_minutes)}",
        f"Session: {_minutes(bill.session_minutes)}",
        f"GPU cost: {dollars(bill.start_up_cents + bill.session_cents)}",
        f"Haiku input: {bill.input_tokens:,} tokens at ${bill.dollars_per_million_input} per million",
        f"Haiku output: {bill.output_tokens:,} tokens at ${bill.dollars_per_million_output} per million",
        f"Haiku cost: {dollars(bill.haiku_cents)}",
        f"Total: {_total(bill)}",
        f"Credits before: {dollars(bill.credits_before)}",
        f"Credits after: {dollars(bill.credits_after)}",
    ]
    if bill.out_of_credits:
        lines.append("Ended because the Host's Credits ran out.")
    return "\n".join(lines)


def _total(bill: Bill) -> str:
    return dollars(bill.start_up_cents + bill.session_cents + bill.haiku_cents)


def _to_the_second(moment: str) -> str:
    """`moment`, as kept, without its fraction of a second."""
    return datetime.fromisoformat(moment).isoformat(timespec="seconds")


def _hourly(dollars_per_hour: str) -> str:
    """The exact price a Receipt keeps, as a person reads it: to the cent."""
    return dollars(_whole_cents(Decimal(dollars_per_hour) * 100))


def _minutes(minutes: int) -> str:
    return f"{minutes} minute" if minutes == 1 else f"{minutes} minutes"
