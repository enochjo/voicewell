import math
from dataclasses import dataclass
from datetime import datetime

from voicewell.front_desk.credits.costs import BILLED_UNIT, PRICES, Bill, BillSoFar, Figures
from voicewell.shared.desk_link import HAIKU, HaikuUse
from voicewell.shared.money import Money, cents_of, dollars, dollars_of, whole_cents
from voicewell.shared.names import MadeName
from voicewell.shared.wire import read_any_version

_IS_CLOSED = "a Tab that is closed is charged no more"


@dataclass(frozen=True)
class OpenTab:
    group: MadeName
    credits_before: int
    haiku: HaikuUse
    out_of_credits: bool


@dataclass(frozen=True)
class Receipt:
    group: MadeName
    started_at: datetime
    ended_at: datetime
    graphics_card: str
    hourly_price: Money
    start_up_minutes: int
    start_up_cost: Money
    session_minutes: int
    session_cost: Money
    translator: str
    input_tokens: int
    input_price: Money
    output_tokens: int
    output_price: Money
    translation_cost: Money
    total: Money
    credits_before: Money
    credits_after: Money
    out_of_credits: bool


type TabNow = OpenTab | Receipt


@dataclass(frozen=True)
class Due:
    cents: int


@dataclass(frozen=True)
class ChargedSoFar:
    bill: BillSoFar
    minutes_left: int


@dataclass(frozen=True)
class ChargedInAll:
    bill: Bill
    credits_after: int


@dataclass(frozen=True)
class NothingRented:
    pass


type TabHappening = ChargedSoFar | ChargedInAll | NothingRented


def begun(group: MadeName, credits_before: int) -> OpenTab:
    return OpenTab(group, credits_before, HaikuUse(HAIKU, 0, output_tokens=0), out_of_credits=False)


def tab_saved(text: str) -> TabNow:
    return read_any_version(text, TabNow)


def after(tab: TabNow, happened: TabHappening) -> TabNow | None:
    then: TabNow | None
    match tab:
        case OpenTab():
            then = _after_open(tab, happened)
        case Receipt():
            then = tab
    return then


def _after_open(tab: OpenTab, happened: TabHappening) -> OpenTab | Receipt | None:
    match happened:
        case ChargedSoFar(bill, minutes_left):
            haiku = _most(tab.haiku, heard=bill.cost.haiku)
            return OpenTab(tab.group, tab.credits_before, haiku, out_of_credits=minutes_left < 1)
        case ChargedInAll():
            return _closed(tab, happened)
        case NothingRented():
            return None


def _closed(tab: OpenTab, happened: ChargedInAll) -> Receipt:
    cost, haiku = happened.bill.cost, _most(tab.haiku, heard=happened.bill.cost.haiku)
    price, figures = PRICES[haiku.model], _figures_in_all(tab, happened.bill)
    return Receipt(
        group=tab.group,
        started_at=cost.rented_at,
        ended_at=happened.bill.ended_at,
        graphics_card=cost.card.removeprefix("NVIDIA "),
        hourly_price=dollars(whole_cents(cents_of(cost.dollars_per_hour))),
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
        credits_after=dollars(happened.credits_after),
        out_of_credits=tab.out_of_credits,
    )


def due_so_far(tab: TabNow, bill: BillSoFar, *, now: datetime) -> Due:
    cost = bill.cost
    match tab:
        case OpenTab(haiku=haiku):
            minutes = (now - cost.rented_at) // BILLED_UNIT + 1
            return Due(Figures.of(cost, minutes, _most(haiku, heard=cost.haiku)).total_cents)
        case Receipt():
            raise ValueError(_IS_CLOSED)


def due_in_all(tab: TabNow, bill: Bill) -> Due:
    match tab:
        case OpenTab():
            return Due(_figures_in_all(tab, bill).total_cents)
        case Receipt():
            raise ValueError(_IS_CLOSED)


def receipt_of(tab: TabNow) -> Receipt | None:
    match tab:
        case OpenTab():
            return None
        case Receipt():
            return tab


def _figures_in_all(tab: OpenTab, bill: Bill) -> Figures:
    minutes = math.ceil((bill.ended_at - bill.cost.rented_at) / BILLED_UNIT)
    return Figures.of(bill.cost, minutes, _most(tab.haiku, heard=bill.cost.haiku))


def _most(so_far: HaikuUse, *, heard: HaikuUse | None) -> HaikuUse:
    if heard is None:
        return so_far
    return HaikuUse(
        heard.model,
        max(so_far.input_tokens, heard.input_tokens),
        output_tokens=max(so_far.output_tokens, heard.output_tokens),
    )
