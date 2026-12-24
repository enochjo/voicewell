"""Tabs: what each session costs its Host, from the tap that starts it until it is a Receipt."""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from voicewell.front_desk.credits.ledger import Ledger, dollars
from voicewell.front_desk.database import AccountId, Database, SessionNumber
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HaikuUse
from voicewell.shared.wire import read_any_version, written

__all__ = ["PRICES", "ModelPrice", "Receipt", "SessionCost", "Tabs"]

# How many minutes of a GPU a Host's Credits must cover to start a session on it.
FIRST_MINUTES = 10
# What Haiku's translations in a session's first 10 minutes may cost, in US cents, on top of its GPU's. Guessed.
HAIKU_ALLOWANCE_CENTS = 10

_MINUTE = timedelta(minutes=1)


@dataclass(frozen=True)
class ModelPrice:
    """A translator's model as a Receipt names it, and its price in US dollars per million tokens, read and written."""

    name: str
    input_dollars: Decimal
    output_dollars: Decimal


# Every model a running session may translate with, by Anthropic's name, the shipped Config's first. Haiku's price is for
# prompts up to 100,000 tokens (platform.claude.com/docs/en/about-claude/pricing, 18 Dec 2026).
PRICES: Mapping[str, ModelPrice] = {
    "claude-haiku-5-5": ModelPrice("Haiku 5.5", Decimal("0.10"), Decimal("0.50")),
}


@dataclass(frozen=True)
class Receipt:
    """What one ended session cost its Host, as it is stored, sent to the Phone page and shown to the owner. Money is in words,
    such as $0.13, and the two token prices are per million. The start-up's cost and the session's add up to what the
    graphics card cost."""

    group: str
    started_at: datetime
    ended_at: datetime
    graphics_card: str
    hourly_price: str
    start_up_minutes: int
    start_up_cost: str
    session_minutes: int
    session_cost: str
    translator: str
    input_tokens: int
    input_price: str
    output_tokens: int
    output_price: str
    translation_cost: str
    total: str
    credits_before: str
    credits_after: str
    # Whether the session ended as its Host's Credits ran out.
    out_of_credits: bool


@dataclass(frozen=True)
class SessionCost:
    """What a session's cost follows from: its GPU, a `card` by RunPod's name for it, rented at `rented_at` for
    `dollars_per_hour`, its disk included, when the session was first ready, if it was yet, and Haiku's use as last heard,
    None for nothing new. Use heard late or twice changes nothing, as each count only grows."""

    card: str
    dollars_per_hour: Decimal
    rented_at: datetime
    ready_at: datetime | None
    haiku: HaikuUse | None


@dataclass(frozen=True)
class OpenTab:
    """A Tab as it is stored while open: its Group's name, the cents its Host held as it opened, Haiku's use so far, and
    whether the last charge left too little for a minute more. Closed, a Receipt is stored in its place."""

    group: str
    credits_before: int
    haiku: HaikuUse
    out_of_credits: bool


class Tabs:
    """The Tab of every session, kept in `database`, each paid from its Host's Credits as it grows. Closed, it is the
    session's Receipt, which never changes."""

    def __init__(self, database: Database, clock: Clock) -> None:
        self._database = database
        self._clock = clock
        self._ledger = Ledger(database, clock)
        with database.changing() as tables:
            # `kept` is an OpenTab or a Receipt.
            tables.execute(
                "CREATE TABLE IF NOT EXISTS tabs (session INTEGER PRIMARY KEY, host INTEGER NOT NULL, "
                "open INTEGER NOT NULL, kept TEXT NOT NULL)"
            )

    def open(self, session: SessionNumber, host: AccountId, group_name: str) -> None:
        """Opens the Tab of the new `session`, held for the Group named `group_name`. Open it in the block that writes the
        session, as until it is closed or dropped its Host can't be refunded or deleted."""
        with self._database.changing() as tables:
            tab = OpenTab(group_name, self._ledger.held(host).cents, HaikuUse(next(iter(PRICES)), 0, 0), False)
            tables.execute("INSERT INTO tabs VALUES (?, ?, TRUE, ?)", (session, host, written(tab)))

    def none_affordable(self, host: AccountId) -> str | None:
        """Why `host` can have no session, whatever its GPU would cost, in words for them, or None when it depends on that."""
        held = self._ledger.held(host).cents
        # Every GPU costs something on top of it.
        if held > HAIKU_ALLOWANCE_CENTS:
            return None
        return (
            f"You have {dollars(held)} of Credits, which doesn't cover a session's first {FIRST_MINUTES} minutes. Buy "
            "Credits to start one."
        )

    def too_dear(self, session: SessionNumber, dollars_per_hour: Decimal) -> str | None:
        """Why the Host of `session` can't have it on a GPU costing `dollars_per_hour`, in words for them, or None when their
        Credits cover its first minutes."""
        needed = math.ceil(_gpu_cents(dollars_per_hour, FIRST_MINUTES)) + HAIKU_ALLOWANCE_CENTS
        host, _kept = self._tab(session)
        held = self._ledger.held(host).cents
        if held >= needed:
            return None
        return (
            f"Starting a session needs {dollars(needed)} of Credits, enough for its first {FIRST_MINUTES} minutes. You "
            f"have {dollars(held)}. Buy Credits to start one."
        )

    def charge(self, session: SessionNumber, cost: SessionCost) -> int:
        """Has the Host pay for each minute of the GPU begun by now, and for Haiku. Answers how many whole minutes more their
        Credits cover. Those may go below nothing. A closed Tab charges nothing more."""
        with self._database.changing() as tables:
            host, tab = self._tab(session)
            if isinstance(tab, OpenTab):
                haiku = _most(tab.haiku, cost.haiku)
                minutes = (self._clock.now() - cost.rented_at) // _MINUTE + 1
                self._ledger.bring_to(host, session, _Figures.of(cost, minutes, haiku).total_cents)
                tab = OpenTab(tab.group, tab.credits_before, haiku, self._minutes_left(host, cost) < 1)
                tables.execute("UPDATE tabs SET kept = ? WHERE session = ?", (written(tab), session))
            return self._minutes_left(host, cost)

    def close(self, session: SessionNumber, cost: SessionCost, ended_at: datetime) -> None:
        """Charges as `charge` does, but until `ended_at`, paying back any minute charged beyond it, and makes the Tab the
        Receipt. The first close stands."""
        with self._database.changing() as tables:
            host, tab = self._tab(session)
            if isinstance(tab, Receipt):
                return
            haiku = _most(tab.haiku, cost.haiku)
            price = PRICES[haiku.model]
            figures = _Figures.of(cost, math.ceil((ended_at - cost.rented_at) / _MINUTE), haiku)
            self._ledger.bring_to(host, session, figures.total_cents)
            receipt = Receipt(
                group=tab.group,
                started_at=cost.rented_at,
                ended_at=ended_at,
                # Every GPU rented is NVIDIA's, so its maker's name says nothing.
                graphics_card=cost.card.removeprefix("NVIDIA "),
                hourly_price=dollars(_whole_cents(cost.dollars_per_hour * 100)),
                start_up_minutes=figures.start_up_minutes,
                start_up_cost=dollars(figures.start_up_cents),
                session_minutes=figures.session_minutes,
                session_cost=dollars(figures.session_cents),
                translator=price.name,
                input_tokens=haiku.input_tokens,
                input_price=f"${price.input_dollars}",
                output_tokens=haiku.output_tokens,
                output_price=f"${price.output_dollars}",
                translation_cost=dollars(figures.haiku_cents),
                total=dollars(figures.total_cents),
                credits_before=dollars(tab.credits_before),
                credits_after=dollars(self._ledger.held(host).cents),
                # As the last charge left it: what is paid back here doesn't change why the session ended.
                out_of_credits=tab.out_of_credits,
            )
            tables.execute("UPDATE tabs SET open = FALSE, kept = ? WHERE session = ?", (written(receipt), session))

    def drop(self, session: SessionNumber) -> None:
        """Takes away the Tab of a `session` that rented nothing, so cost nothing and gets no Receipt."""
        with self._database.changing() as tables:
            tables.execute("DELETE FROM tabs WHERE session = ? AND open", (session,))

    def receipt(self, session: SessionNumber) -> Receipt | None:
        """The Receipt of `session`, once its Tab is closed."""
        return next(iter(self._receipts("session = ?", session)), None)

    def receipts(self, host: AccountId) -> tuple[Receipt, ...]:
        """The Receipt of every session `host` paid for, newest first."""
        return self._receipts("host = ?", host)

    def any_open(self, host: AccountId) -> bool:
        """Whether any session may still cost `host` Credits."""
        return bool(self._database.read("SELECT 1 FROM tabs WHERE host = ? AND open", host))

    def _receipts(self, condition: str, value: int) -> tuple[Receipt, ...]:
        rows = self._database.read(f"SELECT kept FROM tabs WHERE {condition} AND NOT open ORDER BY session DESC", value)
        return tuple(read_any_version(kept, Receipt) for (kept,) in rows)

    def _tab(self, session: SessionNumber) -> tuple[AccountId, OpenTab | Receipt]:
        """The Host of `session`, and its Tab."""
        ((host, kept),) = self._database.read("SELECT host, kept FROM tabs WHERE session = ?", session)
        return host, read_any_version(kept, OpenTab | Receipt)

    def _minutes_left(self, host: AccountId, cost: SessionCost) -> int:
        """How many whole minutes more of the GPU `host`'s Credits cover."""
        return max(0, math.floor(self._ledger.held(host).cents * 60 / (cost.dollars_per_hour * 100)))


@dataclass(frozen=True)
class _Figures:
    """What a session costs, part by part, in whole cents. Its GPU's minutes before it was ready are its start-up's."""

    start_up_minutes: int
    start_up_cents: int
    session_minutes: int
    session_cents: int
    haiku_cents: int

    @classmethod
    def of(cls, cost: SessionCost, minutes: int, haiku: HaikuUse) -> "_Figures":
        """What `minutes` of the GPU, one at least, and Haiku's use `haiku` cost."""
        minutes = start_up = max(1, minutes)
        if cost.ready_at is not None:
            start_up = min(minutes, max(1, math.ceil((cost.ready_at - cost.rented_at) / _MINUTE)))
        start_up_cents = _whole_cents(_gpu_cents(cost.dollars_per_hour, start_up))
        # The rest of the whole, so the two parts never round to a cent more than the GPU cost.
        session_cents = _whole_cents(_gpu_cents(cost.dollars_per_hour, minutes)) - start_up_cents
        price = PRICES[haiku.model]
        haiku_cents = _whole_cents(
            (haiku.input_tokens * price.input_dollars + haiku.output_tokens * price.output_dollars) * 100 / 1_000_000
        )
        return cls(start_up, start_up_cents, minutes - start_up, session_cents, haiku_cents)

    @property
    def total_cents(self) -> int:
        return self.start_up_cents + self.session_cents + self.haiku_cents


def _most(so_far: HaikuUse, heard: HaikuUse | None) -> HaikuUse:
    """Haiku's use, going by all that was heard, in whatever order."""
    if heard is None:
        return so_far
    return HaikuUse(
        heard.model,
        max(so_far.input_tokens, heard.input_tokens),
        max(so_far.output_tokens, heard.output_tokens),
    )


def _gpu_cents(dollars_per_hour: Decimal, minutes: int) -> Decimal:
    """What `minutes` of a GPU cost, in cents, exactly."""
    return dollars_per_hour * 100 * minutes / 60


def _whole_cents(exact: Decimal) -> int:
    """`exact`, an amount in cents, rounded to whole cents, a half cent up."""
    return int(exact.quantize(Decimal(1), ROUND_HALF_UP))
