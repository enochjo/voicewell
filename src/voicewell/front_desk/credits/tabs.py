import math
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from typing import Literal

from voicewell.front_desk.credits.cents import Cents
from voicewell.front_desk.credits.ledger import Ledger
from voicewell.front_desk.credits.model_prices import PRICES, ModelPrice, TokensCost
from voicewell.front_desk.ids import SessionNumber
from voicewell.gpus import Card, RentedGpu, card_shown
from voicewell.hosting.database import Database
from voicewell.hosting.groups import AccountId
from voicewell.hosting.page_asks import Receipt
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import NO_HAIKU, HaikuUse
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.wire import read_any_version, written

__all__ = ["CreditsLeft", "Tabs"]

_HAIKU_ALLOWANCE = Cents(10)

_BILLED_UNIT = timedelta(minutes=1)
_LOW_AT_MINUTES_LEFT = 5


type CreditsLeft = Literal["go_on", "running_low", "ran_out"]


@dataclass(frozen=True)
class Rental:
    card: str
    dollars_per_hour: Decimal
    rented_at: datetime


@dataclass(frozen=True)
class OpenTab:
    group: str
    speech_models: SpeechModels
    credits_before: Cents
    rental: Rental | None
    haiku: HaikuUse
    ran_out: bool

    def after(self, news: RentedGpu | HaikuUse) -> "OpenTab":
        if isinstance(news, RentedGpu):
            return replace(self, rental=Rental(news.card, news.dollars_per_hour, news.rented_at))
        most_read = max(self.haiku.input_tokens, news.input_tokens)
        most_written = max(self.haiku.output_tokens, news.output_tokens)
        return replace(self, haiku=HaikuUse(news.model, most_read, most_written))


@dataclass(frozen=True)
class Figures:
    start_up_minutes: int
    start_up: Cents
    session_minutes: int
    session: Cents
    haiku: TokensCost

    @classmethod
    def of(cls, rental: Rental, minutes: int, haiku: HaikuUse, *, live_at: datetime | None) -> "Figures":
        minutes = start_up_minutes = max(1, minutes)
        if live_at is not None:
            start_up_minutes = min(minutes, max(1, math.ceil((live_at - rental.rented_at) / _BILLED_UNIT)))
        start_up = _whole_cents(_gpu_cents(rental.dollars_per_hour, start_up_minutes))
        session = _whole_cents(_gpu_cents(rental.dollars_per_hour, minutes)) - start_up
        tokens = PRICES[haiku.model].cost_of(haiku.input_tokens, output_tokens=haiku.output_tokens)
        return cls(start_up_minutes, start_up, minutes - start_up_minutes, session, tokens)

    @property
    def total(self) -> Cents:
        return self.start_up + self.session + self.haiku.total


@dataclass(frozen=True)
class ClosedTab:
    group: str
    speech_models: SpeechModels
    rental: Rental
    ended_at: datetime
    haiku: HaikuUse
    haiku_price: ModelPrice
    figures: Figures
    credits_before: Cents
    credits_after: Cents
    ran_out: bool

    def shown(self) -> Receipt:
        return Receipt(
            group=self.group,
            started_at=self.rental.rented_at,
            ended_at=self.ended_at,
            graphics_card=card_shown(self.rental.card),
            hourly_price=str(_whole_cents(self.rental.dollars_per_hour * 100)),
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
            out_of_credits=self.ran_out,
            speech_models=self.speech_models,
            input_cost=str(self.figures.haiku.input),
            output_cost=str(self.figures.haiku.output),
        )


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
            held = self._ledger.held(host).credits
            tab = OpenTab(group_name, speech_models, held, rental=None, haiku=NO_HAIKU, ran_out=False)
            tables.execute("INSERT INTO tabs VALUES (?, ?, TRUE, ?)", session, host, written(tab))

    def why_none_affordable(self, host: AccountId, *, first_minutes: int) -> str | None:
        held = self._ledger.held(host).credits
        if held > _HAIKU_ALLOWANCE:
            return None
        return (
            f"You have {held} of Credits, which doesn't cover a session's first {first_minutes} minutes. Buy "
            "Credits to start one."
        )

    def why_too_dear(self, host: AccountId, card: Card, *, first_minutes: int) -> str | None:
        needed = Cents.rounded(_gpu_cents(card.dollars_per_hour, first_minutes), ROUND_CEILING) + _HAIKU_ALLOWANCE
        held = self._ledger.held(host).credits
        if held >= needed:
            return None
        return (
            f"Starting a session needs {needed} of Credits, enough for its first {first_minutes} minutes. You "
            f"have {held}. Buy Credits to start one."
        )

    def hear(self, session: SessionNumber, news: RentedGpu | HaikuUse) -> None:
        with self._database.changing():
            tab = self._tab(session)
            if isinstance(tab, OpenTab):
                self._keep(session, tab.after(news))

    def charge(self, session: SessionNumber) -> CreditsLeft:
        with self._database.changing():
            host, tab = self._host_of(session), self._tab(session)
            assert isinstance(tab, OpenTab), "a session under way has its Tab open"
            assert tab.rental is not None, "a session under way has its GPU"
            minutes = (self._clock.now() - tab.rental.rented_at) // _BILLED_UNIT + 1
            self._ledger.bring_to(host, session, Figures.of(tab.rental, minutes, tab.haiku, live_at=None).total)
            left = _left(self._ledger.held(host).credits, tab.rental.dollars_per_hour)
            self._keep(session, replace(tab, ran_out=left == "ran_out"))
        return left

    def close(self, session: SessionNumber, *, live_at: datetime | None, ended_at: datetime) -> None:
        with self._database.changing() as tables:
            tab = self._tab(session)
            if not isinstance(tab, OpenTab):
                return
            if tab.rental is None:
                tables.execute("DELETE FROM tabs WHERE session = ?", session)
                return
            host = self._host_of(session)
            minutes = math.ceil((ended_at - tab.rental.rented_at) / _BILLED_UNIT)
            figures = Figures.of(tab.rental, minutes, tab.haiku, live_at=live_at)
            self._ledger.bring_to(host, session, figures.total)
            closed = ClosedTab(
                group=tab.group,
                speech_models=tab.speech_models,
                rental=tab.rental,
                ended_at=ended_at,
                haiku=tab.haiku,
                haiku_price=PRICES[tab.haiku.model],
                figures=figures,
                credits_before=tab.credits_before,
                credits_after=self._ledger.held(host).credits,
                ran_out=tab.ran_out,
            )
            self._keep(session, closed)

    def card_of(self, session: SessionNumber) -> str | None:
        tab = self._tab(session)
        return None if tab is None or tab.rental is None else tab.rental.card

    def receipt(self, session: SessionNumber) -> Receipt | None:
        tab = self._tab(session)
        return tab.shown() if isinstance(tab, ClosedTab) else None

    def receipts(self, host: AccountId) -> tuple[Receipt, ...]:
        closed = self._database.read(
            "SELECT kept FROM tabs WHERE host = ? AND NOT open ORDER BY session DESC", str, host
        )
        return tuple(read_any_version(kept, ClosedTab).shown() for kept in closed)

    def erase(self) -> None:
        with self._database.changing() as tables:
            tables.execute("DELETE FROM tabs")

    def any_open(self, host: AccountId) -> bool:
        return bool(self._database.read("SELECT 1 FROM tabs WHERE host = ? AND open", int, host))

    def _host_of(self, session: SessionNumber) -> AccountId:
        (host,) = self._database.read("SELECT host FROM tabs WHERE session = ?", AccountId, session)
        return host

    def _tab(self, session: SessionNumber) -> OpenTab | ClosedTab | None:
        kept = self._database.read("SELECT kept FROM tabs WHERE session = ?", str, session)
        return read_any_version(kept[0], OpenTab | ClosedTab) if kept else None

    def _keep(self, session: SessionNumber, tab: OpenTab | ClosedTab) -> None:
        with self._database.changing() as tables:
            is_open = isinstance(tab, OpenTab)
            tables.execute("UPDATE tabs SET open = ?, kept = ? WHERE session = ?", is_open, written(tab), session)


def _left(held: Cents, dollars_per_hour: Decimal) -> CreditsLeft:
    minutes_left = math.floor(held.count * 60 / (dollars_per_hour * 100))
    if minutes_left < 1:
        return "ran_out"
    return "running_low" if minutes_left <= _LOW_AT_MINUTES_LEFT else "go_on"


def _gpu_cents(dollars_per_hour: Decimal, minutes: int) -> Decimal:
    return dollars_per_hour * 100 * minutes / 60


def _whole_cents(exact: Decimal) -> Cents:
    return Cents.rounded(exact, ROUND_HALF_UP)
