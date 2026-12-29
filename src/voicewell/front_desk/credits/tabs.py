import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from voicewell.front_desk.credits.ledger import Ledger
from voicewell.front_desk.database import AccountId, Database, SessionNumber
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HAIKU, HaikuUse
from voicewell.shared.money import dollars, dollars_of
from voicewell.shared.wire import read_any_version, written

__all__ = ["Receipt", "SessionCost", "Tabs"]

_FIRST_MINUTES = 10
_HAIKU_ALLOWANCE_CENTS = 10

_BILLED_UNIT = timedelta(minutes=1)


@dataclass(frozen=True)
class _ModelPrice:
    name: str
    input_dollars: Decimal
    output_dollars: Decimal


_PRICES: Mapping[str, _ModelPrice] = {
    HAIKU: _ModelPrice("Haiku 5.5", Decimal("0.10"), Decimal("0.50")),
}


@dataclass(frozen=True)
class Receipt:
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
    out_of_credits: bool


@dataclass(frozen=True)
class SessionCost:
    card: str
    dollars_per_hour: Decimal
    rented_at: datetime
    ready_at: datetime | None
    haiku: HaikuUse | None


@dataclass(frozen=True)
class OpenTab:
    group: str
    credits_before: int
    haiku: HaikuUse
    out_of_credits: bool


@dataclass(frozen=True)
class _KeptTab:
    kept: str


@dataclass(frozen=True)
class _TabsHost:
    host: AccountId


class Tabs:
    def __init__(self, database: Database, clock: Clock) -> None:
        self._database = database
        self._clock = clock
        self._ledger = Ledger(database, clock)
        with database.changing() as tables:
            tables.execute(
                "CREATE TABLE IF NOT EXISTS tabs (session INTEGER PRIMARY KEY, host INTEGER NOT NULL, "
                "open INTEGER NOT NULL, kept TEXT NOT NULL)"
            )

    def open(self, session: SessionNumber, host: AccountId, group_name: str) -> None:
        with self._database.changing() as tables:
            held, haiku = self._ledger.held(host).cents, HaikuUse(HAIKU, 0, 0)
            tab = OpenTab(group_name, held, haiku, out_of_credits=False)
            tables.execute("INSERT INTO tabs VALUES (?, ?, TRUE, ?)", (session, host, written(tab)))

    def none_affordable(self, host: AccountId) -> str | None:
        held = self._ledger.held(host).cents
        if held > _HAIKU_ALLOWANCE_CENTS:
            return None
        return (
            f"You have {dollars(held)} of Credits, which doesn't cover a session's first {_FIRST_MINUTES} minutes. Buy "
            "Credits to start one."
        )

    def too_dear(self, session: SessionNumber, dollars_per_hour: Decimal) -> str | None:
        needed = math.ceil(_gpu_cents(dollars_per_hour, _FIRST_MINUTES)) + _HAIKU_ALLOWANCE_CENTS
        held = self._ledger.held(self._host_of(session)).cents
        if held >= needed:
            return None
        return (
            f"Starting a session needs {dollars(needed)} of Credits, enough for its first {_FIRST_MINUTES} minutes. You "
            f"have {dollars(held)}. Buy Credits to start one."
        )

    def charge(self, session: SessionNumber, cost: SessionCost) -> int:
        with self._database.changing():
            host, tab = self._host_of(session), self._open_tab(session)
            haiku = _most(tab.haiku, heard=cost.haiku)
            minutes = (self._clock.now() - cost.rented_at) // _BILLED_UNIT + 1
            self._ledger.bring_to(host, session, _Figures.of(cost, minutes, haiku).total_cents)
            minutes_left = max(0, math.floor(self._ledger.held(host).cents * 60 / (cost.dollars_per_hour * 100)))
            tab = OpenTab(tab.group, tab.credits_before, haiku, out_of_credits=minutes_left < 1)
            self._keep(session, tab)
        return minutes_left

    def close(self, session: SessionNumber, cost: SessionCost, ended_at: datetime) -> None:
        with self._database.changing():
            host, tab = self._host_of(session), self._open_tab(session)
            haiku = _most(tab.haiku, heard=cost.haiku)
            price = _PRICES[haiku.model]
            figures = _Figures.of(cost, math.ceil((ended_at - cost.rented_at) / _BILLED_UNIT), haiku)
            self._ledger.bring_to(host, session, figures.total_cents)
            receipt = Receipt(
                group=tab.group,
                started_at=cost.rented_at,
                ended_at=ended_at,
                graphics_card=cost.card.removeprefix("NVIDIA "),
                hourly_price=dollars(_whole_cents(cost.dollars_per_hour * 100)),
                start_up_minutes=figures.start_up_minutes,
                start_up_cost=dollars(figures.start_up_cents),
                session_minutes=figures.session_minutes,
                session_cost=dollars(figures.session_cents),
                translator=price.name,
                input_tokens=haiku.input_tokens,
                input_price=dollars_of(price.input_dollars),
                output_tokens=haiku.output_tokens,
                output_price=dollars_of(price.output_dollars),
                translation_cost=dollars(figures.haiku_cents),
                total=dollars(figures.total_cents),
                credits_before=dollars(tab.credits_before),
                credits_after=dollars(self._ledger.held(host).cents),
                out_of_credits=tab.out_of_credits,
            )
            self._keep(session, receipt)

    def _keep(self, session: SessionNumber, tab: OpenTab | Receipt) -> None:
        with self._database.changing() as tables:
            is_open = isinstance(tab, OpenTab)
            tables.execute("UPDATE tabs SET open = ?, kept = ? WHERE session = ?", (is_open, written(tab), session))

    def drop(self, session: SessionNumber) -> None:
        with self._database.changing() as tables:
            tables.execute("DELETE FROM tabs WHERE session = ? AND open", (session,))

    def receipt(self, session: SessionNumber) -> Receipt | None:
        closed = self._database.read(_KeptTab, "SELECT kept FROM tabs WHERE session = ? AND NOT open", session)
        return next(iter(_as_receipts(closed)), None)

    def receipts(self, host: AccountId) -> tuple[Receipt, ...]:
        return _as_receipts(
            self._database.read(
                _KeptTab, "SELECT kept FROM tabs WHERE host = ? AND NOT open ORDER BY session DESC", host
            )
        )

    def any_open(self, host: AccountId) -> bool:
        return bool(self._database.read(_KeptTab, "SELECT kept FROM tabs WHERE host = ? AND open", host))

    def _host_of(self, session: SessionNumber) -> AccountId:
        (tab,) = self._database.read(_TabsHost, "SELECT host FROM tabs WHERE session = ?", session)
        return tab.host

    def _open_tab(self, session: SessionNumber) -> OpenTab:
        (tab,) = self._database.read(_KeptTab, "SELECT kept FROM tabs WHERE session = ?", session)
        return read_any_version(tab.kept, OpenTab)


@dataclass(frozen=True)
class _Figures:
    start_up_minutes: int
    start_up_cents: int
    session_minutes: int
    session_cents: int
    haiku_cents: int

    @classmethod
    def of(cls, cost: SessionCost, minutes: int, haiku: HaikuUse) -> "_Figures":
        minutes = start_up = max(1, minutes)
        if cost.ready_at is not None:
            start_up = min(minutes, max(1, math.ceil((cost.ready_at - cost.rented_at) / _BILLED_UNIT)))
        start_up_cents = _whole_cents(_gpu_cents(cost.dollars_per_hour, start_up))
        session_cents = _whole_cents(_gpu_cents(cost.dollars_per_hour, minutes)) - start_up_cents
        price = _PRICES[haiku.model]
        haiku_cents = _whole_cents(
            (haiku.input_tokens * price.input_dollars + haiku.output_tokens * price.output_dollars) * 100 / 1_000_000
        )
        return cls(start_up, start_up_cents, minutes - start_up, session_cents, haiku_cents)

    @property
    def total_cents(self) -> int:
        return self.start_up_cents + self.session_cents + self.haiku_cents


def _as_receipts(tabs: Sequence[_KeptTab]) -> tuple[Receipt, ...]:
    return tuple(read_any_version(tab.kept, Receipt) for tab in tabs)


def _most(so_far: HaikuUse, *, heard: HaikuUse | None) -> HaikuUse:
    if heard is None:
        return so_far
    return HaikuUse(
        heard.model,
        max(so_far.input_tokens, heard.input_tokens),
        max(so_far.output_tokens, heard.output_tokens),
    )


def _gpu_cents(dollars_per_hour: Decimal, minutes: int) -> Decimal:
    return dollars_per_hour * 100 * minutes / 60


def _whole_cents(exact: Decimal) -> int:
    return int(exact.quantize(Decimal(1), ROUND_HALF_UP))
