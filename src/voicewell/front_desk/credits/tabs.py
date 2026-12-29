import math
from dataclasses import dataclass
from decimal import Decimal

from voicewell.front_desk.credits.costs import Bill, BillSoFar, NothingToPay, gpu_cents
from voicewell.front_desk.credits.ledger import Ledger
from voicewell.front_desk.credits.tab_life import (
    ChargedInAll,
    ChargedSoFar,
    NothingRented,
    Receipt,
    TabHappening,
    TabNow,
    after,
    begun,
    due_in_all,
    due_so_far,
    receipt_of,
    tab_saved,
)
from voicewell.front_desk.database import AccountId, Database, SessionNumber
from voicewell.shared.clock import Clock
from voicewell.shared.money import cents_of, dollars
from voicewell.shared.names import MadeName
from voicewell.shared.wire import written

__all__ = ["Receipt", "Tabs"]

_FIRST_MINUTES = 10
_HAIKU_ALLOWANCE_CENTS = 10


@dataclass(frozen=True)
class _Column:
    name: str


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
                "kept TEXT NOT NULL)"
            )
            if database.read(_Column, "SELECT name FROM pragma_table_info('tabs') WHERE name = 'open'"):
                tables.execute("ALTER TABLE tabs DROP COLUMN open")

    def open(self, session: SessionNumber, host: AccountId, group_name: MadeName) -> None:
        with self._database.changing() as tables:
            tab = begun(group_name, self._ledger.held(host).cents)
            tables.execute("INSERT INTO tabs VALUES (?, ?, ?)", (session, host, written(tab)))

    def none_affordable(self, host: AccountId) -> str | None:
        held = self._ledger.held(host).cents
        if held > _HAIKU_ALLOWANCE_CENTS:
            return None
        return (
            f"You have {dollars(held)} of Credits, which doesn't cover a session's first {_FIRST_MINUTES} minutes. Buy "
            "Credits to start one."
        )

    def too_dear(self, session: SessionNumber, dollars_per_hour: Decimal) -> str | None:
        needed = math.ceil(gpu_cents(dollars_per_hour, _FIRST_MINUTES)) + _HAIKU_ALLOWANCE_CENTS
        held = self._ledger.held(self._host_of(session)).cents
        if held >= needed:
            return None
        return (
            f"Starting a session needs {dollars(needed)} of Credits, enough for its first {_FIRST_MINUTES} minutes. You "
            f"have {dollars(held)}. Buy Credits to start one."
        )

    def charge(self, session: SessionNumber, bill: BillSoFar) -> int:
        with self._database.changing():
            host, due = self._host_of(session), due_so_far(self._of(session), bill, now=self._clock.now())
            self._ledger.bring_to(host, session, due)
            an_hour = cents_of(bill.cost.dollars_per_hour)
            minutes_left = max(0, math.floor(self._ledger.held(host).cents * 60 / an_hour))
            self._happens(session, ChargedSoFar(bill, minutes_left))
        return minutes_left

    def settle(self, session: SessionNumber, bill: Bill | NothingToPay) -> None:
        with self._database.changing():
            match bill:
                case Bill():
                    host, due = self._host_of(session), due_in_all(self._of(session), bill)
                    self._ledger.bring_to(host, session, due)
                    self._happens(session, ChargedInAll(bill, self._ledger.held(host).cents))
                case NothingToPay():
                    self._happens(session, NothingRented())

    def _happens(self, session: SessionNumber, happened: TabHappening) -> None:
        with self._database.changing() as tables:
            tab = after(self._of(session), happened)
            if tab is None:
                tables.execute("DELETE FROM tabs WHERE session = ?", (session,))
            else:
                tables.execute("UPDATE tabs SET kept = ? WHERE session = ?", (written(tab), session))

    def receipt(self, session: SessionNumber) -> Receipt | None:
        kept = self._database.read(_KeptTab, "SELECT kept FROM tabs WHERE session = ?", session)
        return next((receipt_of(tab_saved(tab.kept)) for tab in kept), None)

    def receipts(self, host: AccountId) -> tuple[Receipt, ...]:
        kept = self._database.read(_KeptTab, "SELECT kept FROM tabs WHERE host = ? ORDER BY session DESC", host)
        found = (receipt_of(tab_saved(tab.kept)) for tab in kept)
        return tuple(receipt for receipt in found if receipt is not None)

    def any_open(self, host: AccountId) -> bool:
        return bool(
            self._database.read(_KeptTab, "SELECT kept FROM tabs WHERE host = ? AND kept ->> 'kind' != 'receipt'", host)
        )

    def _host_of(self, session: SessionNumber) -> AccountId:
        (tab,) = self._database.read(_TabsHost, "SELECT host FROM tabs WHERE session = ?", session)
        return tab.host

    def _of(self, session: SessionNumber) -> TabNow:
        (tab,) = self._database.read(_KeptTab, "SELECT kept FROM tabs WHERE session = ?", session)
        return tab_saved(tab.kept)
