import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from voicewell.front_desk.credits.cents import Cents
from voicewell.front_desk.credits.ledger import Ledger
from voicewell.front_desk.credits.model_prices import PRICES, ModelPrice, TokensCost
from voicewell.front_desk.credits.old_receipts import OldReceipt
from voicewell.front_desk.ids import SessionNumber
from voicewell.gpus import card_shown
from voicewell.hosting.database import Database
from voicewell.hosting.groups import AccountId
from voicewell.hosting.page_asks import Receipt
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import NO_HAIKU, HaikuUse
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.wire import read_any_version, written

__all__ = ["SessionCost", "Tabs"]

_HAIKU_ALLOWANCE = Cents(10)

_BILLED_UNIT = timedelta(minutes=1)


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
    speech_models: SpeechModels | None = None


@dataclass(frozen=True)
class Figures:
    start_up_minutes: int
    start_up: Cents
    session_minutes: int
    session: Cents
    haiku: TokensCost

    @classmethod
    def of(cls, cost: SessionCost, minutes: int, haiku: HaikuUse) -> "Figures":
        minutes = start_up_minutes = max(1, minutes)
        if cost.ready_at is not None:
            start_up_minutes = min(minutes, max(1, math.ceil((cost.ready_at - cost.rented_at) / _BILLED_UNIT)))
        start_up = _whole_cents(_gpu_cents(cost.dollars_per_hour, start_up_minutes))
        session = _whole_cents(_gpu_cents(cost.dollars_per_hour, minutes)) - start_up
        tokens = PRICES[haiku.model].cost_of(haiku.input_tokens, output_tokens=haiku.output_tokens)
        return cls(start_up_minutes, start_up, minutes - start_up_minutes, session, tokens)

    @property
    def total(self) -> Cents:
        return self.start_up + self.session + self.haiku.total


@dataclass(frozen=True)
class ClosedTab:
    group: str
    started_at: datetime
    ended_at: datetime
    card: str
    dollars_per_hour: Decimal
    haiku: HaikuUse
    haiku_price: ModelPrice
    figures: Figures
    credits_before: Cents
    credits_after: Cents
    out_of_credits: bool
    speech_models: SpeechModels | None

    def shown(self) -> Receipt:
        return Receipt(
            group=self.group,
            started_at=self.started_at,
            ended_at=self.ended_at,
            graphics_card=card_shown(self.card),
            hourly_price=str(_whole_cents(self.dollars_per_hour * 100)),
            start_up_minutes=self.figures.start_up_minutes,
            start_up_cost=str(self.figures.start_up),
            session_minutes=self.figures.session_minutes,
            session_cost=str(self.figures.session),
            translator=self.haiku_price.name,
            input_tokens=self.haiku.input_tokens,
            input_price=f"${self.haiku_price.input_dollars}",
            output_tokens=self.haiku.output_tokens,
            output_price=f"${self.haiku_price.output_dollars}",
            translation_cost=str(self.figures.haiku.total),
            total=str(self.figures.total),
            credits_before=str(self.credits_before),
            credits_after=str(self.credits_after),
            out_of_credits=self.out_of_credits,
            speech_models=self.speech_models,
            input_cost=str(self.figures.haiku.input),
            output_cost=str(self.figures.haiku.output),
        )


type _Closed = ClosedTab | OldReceipt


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

    def open(self, session: SessionNumber, host: AccountId, group_name: str, *, speech_models: SpeechModels) -> None:
        with self._database.changing() as tables:
            held, haiku = self._ledger.held(host).credits, NO_HAIKU
            tab = OpenTab(group_name, held.count, haiku, out_of_credits=False, speech_models=speech_models)
            tables.execute("INSERT INTO tabs VALUES (?, ?, TRUE, ?)", session, host, written(tab))

    def none_affordable(self, host: AccountId, *, first_minutes: int) -> str | None:
        held = self._ledger.held(host).credits
        if held > _HAIKU_ALLOWANCE:
            return None
        return (
            f"You have {held} of Credits, which doesn't cover a session's first {first_minutes} minutes. Buy "
            "Credits to start one."
        )

    def too_dear(self, session: SessionNumber, dollars_per_hour: Decimal, *, first_minutes: int) -> str | None:
        needed = Cents.rounded(_gpu_cents(dollars_per_hour, first_minutes), ROUND_CEILING) + _HAIKU_ALLOWANCE
        held = self._ledger.held(self._host_of(session)).credits
        if held >= needed:
            return None
        return (
            f"Starting a session needs {needed} of Credits, enough for its first {first_minutes} minutes. You "
            f"have {held}. Buy Credits to start one."
        )

    def charge(self, session: SessionNumber, cost: SessionCost) -> int:
        with self._database.changing() as tables:
            host, tab = self._host_of(session), self._open_tab(session)
            haiku = _most(tab.haiku, heard=cost.haiku)
            minutes = (self._clock.now() - cost.rented_at) // _BILLED_UNIT + 1
            self._ledger.bring_to(host, session, Figures.of(cost, minutes, haiku).total)
            minutes_left = max(
                0, math.floor(self._ledger.held(host).credits.count * 60 / (cost.dollars_per_hour * 100))
            )
            tab = replace(tab, haiku=haiku, out_of_credits=minutes_left < 1)
            tables.execute("UPDATE tabs SET kept = ? WHERE session = ?", written(tab), session)
        return minutes_left

    def close(self, session: SessionNumber, cost: SessionCost, ended_at: datetime) -> None:
        with self._database.changing() as tables:
            host, tab = self._host_of(session), self._open_tab(session)
            haiku = _most(tab.haiku, heard=cost.haiku)
            figures = Figures.of(cost, math.ceil((ended_at - cost.rented_at) / _BILLED_UNIT), haiku)
            self._ledger.bring_to(host, session, figures.total)
            closed = ClosedTab(
                group=tab.group,
                started_at=cost.rented_at,
                ended_at=ended_at,
                card=cost.card,
                dollars_per_hour=cost.dollars_per_hour,
                haiku=haiku,
                haiku_price=PRICES[haiku.model],
                figures=figures,
                credits_before=Cents(tab.credits_before),
                credits_after=self._ledger.held(host).credits,
                out_of_credits=tab.out_of_credits,
                speech_models=tab.speech_models,
            )
            tables.execute("UPDATE tabs SET open = FALSE, kept = ? WHERE session = ?", written(closed), session)

    def drop(self, session: SessionNumber) -> None:
        with self._database.changing() as tables:
            tables.execute("DELETE FROM tabs WHERE session = ? AND open", session)

    def receipt(self, session: SessionNumber) -> Receipt | None:
        closed = self._database.read("SELECT kept FROM tabs WHERE session = ? AND NOT open", str, session)
        return next(iter(_as_receipts(closed)), None)

    def receipts(self, host: AccountId) -> tuple[Receipt, ...]:
        return _as_receipts(
            self._database.read("SELECT kept FROM tabs WHERE host = ? AND NOT open ORDER BY session DESC", str, host)
        )

    def any_open(self, host: AccountId) -> bool:
        return bool(self._database.read("SELECT 1 FROM tabs WHERE host = ? AND open", int, host))

    def _host_of(self, session: SessionNumber) -> AccountId:
        (host,) = self._database.read("SELECT host FROM tabs WHERE session = ?", AccountId, session)
        return host

    def _open_tab(self, session: SessionNumber) -> OpenTab:
        (kept,) = self._database.read("SELECT kept FROM tabs WHERE session = ?", str, session)
        return read_any_version(kept, OpenTab)


def _as_receipts(saved: Sequence[str]) -> tuple[Receipt, ...]:
    return tuple(read_any_version(kept, _Closed).shown() for kept in saved)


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


def _whole_cents(exact: Decimal) -> Cents:
    return Cents.rounded(exact, ROUND_HALF_UP)
